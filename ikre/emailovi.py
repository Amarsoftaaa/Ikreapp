"""
Slanje emailova u pozadini.

Svaki email aplikacije ide kroz `posalji_email`: tekst se renderuje odmah,
a samo slanje ide u django-q red, da korisnik ne ceka SMTP server.

Kad je `EMAIL_SINHRONO` ukljucen (zadano u razvoju i testovima), email se
salje odmah, bez pokrenutog `qcluster` procesa.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template import TemplateDoesNotExist
from django.template.loader import render_to_string
from django_q.tasks import async_task

logger = logging.getLogger(__name__)


def apsolutni_link(putanja):
    """Pretvara `/zadaci/5/` u punu adresu za email."""
    return settings.BASE_URL.rstrip("/") + putanja


def posalji_email(primaoci, sablon, kontekst=None):
    """
    Renderuje `<sablon>_predmet.txt`, `<sablon>.txt` i (ako postoji)
    `<sablon>.html`, pa salje email svakom primaocu posebno.

    `primaoci` je lista email adresa; prazne se preskacu.
    """
    kontekst = {"base_url": settings.BASE_URL.rstrip("/"), **(kontekst or {})}
    predmet = " ".join(render_to_string(f"{sablon}_predmet.txt", kontekst).split())
    tekst = render_to_string(f"{sablon}.txt", kontekst)
    try:
        html = render_to_string(f"{sablon}.html", kontekst)
    except TemplateDoesNotExist:  # html verzija nije obavezna
        html = None

    for adresa in {a for a in primaoci if a}:
        try:
            async_task(
                "ikre.emailovi.posalji_odmah",
                adresa,
                predmet,
                tekst,
                html,
                sync=settings.EMAIL_SINHRONO,
                task_name=f"email: {predmet[:60]}",
            )
        except Exception:
            # Podaci su u ovom trenutku vec spremljeni - neuspio email ne smije
            # korisniku pokazati gresku. Zapisuje se u log, a slanje se moze ponoviti.
            logger.exception("Email za %s nije poslan: %s", adresa, predmet)


def posalji_odmah(adresa, predmet, tekst, html=None):
    """Pozadinski posao - stvarno slanje jednog emaila."""
    poruka = EmailMultiAlternatives(predmet, tekst, settings.DEFAULT_FROM_EMAIL, [adresa])
    if html:
        poruka.attach_alternative(html, "text/html")
    poruka.send()
