"""
Poslovna logika za korisnike i sekcije.

View-ovi samo citaju formu i zovu ove funkcije, da ista pravila vaze i za
Administraciju i za testove (i kasnije za druge ulaze).
"""

from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from ikre.emailovi import apsolutni_link, posalji_email
from notifikacije import servisi as obavijesti
from posjete.models import HistorijaZadatka, Posjeta, Zadatak

from .models import Korisnik, Sekcija


def link_za_lozinku(korisnik):
    """Jednokratni link za postavljanje lozinke (vazi PASSWORD_RESET_TIMEOUT)."""
    putanja = reverse(
        "korisnici:postavi_lozinku",
        kwargs={
            "uidb64": urlsafe_base64_encode(force_bytes(korisnik.pk)),
            "token": default_token_generator.make_token(korisnik),
        },
    )
    return apsolutni_link(putanja)


def posalji_pozivnicu(korisnik, pozvao=None):
    """Email novom vođi s linkom za postavljanje lozinke."""
    posalji_email(
        [korisnik.email],
        "korisnici/email/pozivnica",
        {
            "korisnik": korisnik,
            "pozvao": pozvao,
            "link": link_za_lozinku(korisnik),
            "sekcije": list(korisnik.sekcije.order_by("naziv").values_list("naziv", flat=True)),
        },
    )


@transaction.atomic
def postavi_sekcije_vodje(vodja, sekcije, izvrsio=None):
    """
    Vođa vodi tačno izabrane sekcije: nove mu se dodjeljuju (i oduzimaju
    dosadašnjem vođi), a one koje više nisu izabrane ostaju bez vođe.
    """
    izabrane = {s.pk for s in sekcije}
    for sekcija in vodja.sekcije.exclude(pk__in=izabrane):
        dodijeli_vodju(sekcija, None, izvrsio)
    for sekcija in Sekcija.objects.filter(pk__in=izabrane).exclude(vodja=vodja):
        dodijeli_vodju(sekcija, vodja, izvrsio)


@transaction.atomic
def dodijeli_vodju(sekcija, novi_vodja, izvrsio=None):
    """
    Mijenja vođu sekcije i prebacuje mu otvorene zadatke.

    Otvoreni su zadaci koji nisu otkazani, na aktivnim posjetama koje još
    nisu završile. Završeni zadaci ostaju na starom vođi - historija ostaje
    tačna. Vraća listu prebačenih zadataka.
    """
    stari_vodja = sekcija.vodja
    if stari_vodja == novi_vodja:
        return []

    sekcija.vodja = novi_vodja
    sekcija.save(update_fields=["vodja", "izmijenjeno"])

    otvoreni = list(
        Zadatak.objects.select_for_update()
        .filter(
            sekcija=sekcija,
            posjeta__status=Posjeta.Status.AKTIVNA,
            posjeta__datum_odlaska__gt=timezone.now(),
        )
        .exclude(status=Zadatak.Status.OTKAZANO)
    )
    opis = f"{stari_vodja or 'bez vođe'} → {novi_vodja or 'bez vođe'}"
    for zadatak in otvoreni:
        zadatak.vodja = novi_vodja
        zadatak.save(update_fields=["vodja", "izmijenjeno"])
        HistorijaZadatka.objects.create(
            zadatak=zadatak,
            korisnik=izvrsio,
            akcija=HistorijaZadatka.Akcija.VODJA_PROMIJENJEN,
            stari_status=zadatak.status,
            novi_status=zadatak.status,
            komentar=opis,
        )
    if novi_vodja is not None:
        for zadatak in otvoreni:
            obavijesti.preuzet_zadatak(zadatak)
    return otvoreni


@transaction.atomic
def deaktiviraj_vodju(vodja, izvrsio=None):
    """
    Vođa se više ne može prijaviti, a njegove sekcije ostaju bez vođe dok
    admin ne dodijeli novog. Vraća listu sekcija koje su ostale bez vođe.
    """
    sekcije = list(vodja.sekcije.all())
    for sekcija in sekcije:
        dodijeli_vodju(sekcija, None, izvrsio)
    vodja.is_active = False
    vodja.save(update_fields=["is_active", "izmijenjeno"])
    return sekcije


def aktiviraj_vodju(vodja):
    """Vraća pristup. Sekcije se ne vraćaju automatski - dodjeljuju se ponovo."""
    vodja.is_active = True
    vodja.save(update_fields=["is_active", "izmijenjeno"])


def broj_admina():
    return Korisnik.objects.filter(uloga=Korisnik.Uloga.ADMIN, is_active=True).count()
