"""
Obavijesti: zapis pod zvoncetom + email s linkom na zadatak.

Servisi posjeta zovu ove funkcije unutar svoje transakcije. Notifikacija se
sprema odmah, a email ide tek kad transakcija uspije (`on_commit`), pa
korisnik nikad ne dobije email o nečemu što je na kraju vraćeno.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import formats, timezone

from ikre.emailovi import apsolutni_link, posalji_email
from korisnici.models import Korisnik

from .models import Notifikacija

Tip = Notifikacija.Tip

# Ako rok počinje za manje od ovoga, obavijest o novom zadatku služi i kao podsjetnik.
PODSJETNIK_PRIJE = timedelta(hours=24)


def podsjetnik_nepotreban(rok_od):
    """True kad je do početka roka ostalo 24h ili manje - podsjetnik bi stigao odmah."""
    return rok_od - timezone.now() <= PODSJETNIK_PRIJE


def _dt(vrijeme):
    return formats.date_format(timezone.localtime(vrijeme), "d.m.Y. H:i")


def admini():
    return list(Korisnik.objects.filter(uloga=Korisnik.Uloga.ADMIN, is_active=True))


def posalji(primaoci, tip, naslov, tekst="", zadatak=None, posjeta=None):
    """Notifikacija svakom aktivnom primaocu + jedan email svakom, s linkom."""
    primaoci = list({k.pk: k for k in primaoci if k is not None and k.is_active}.values())
    if not primaoci:
        return []
    naslov = naslov[:200]
    nove = Notifikacija.objects.bulk_create(
        Notifikacija(
            korisnik=k, tip=tip, naslov=naslov, tekst=tekst, zadatak=zadatak, posjeta=posjeta
        )
        for k in primaoci
    )
    if zadatak is not None:
        putanja = zadatak.get_absolute_url()
    elif posjeta is not None:
        putanja = posjeta.get_absolute_url()
    else:
        putanja = ""
    adrese = [k.email for k in primaoci]
    kontekst = {"naslov": naslov, "tekst": tekst, "link": apsolutni_link(putanja) if putanja else ""}
    transaction.on_commit(lambda: posalji_email(adrese, "notifikacije/email/obavijest", kontekst))
    return nove


# --- Opisi -----------------------------------------------------------------


def _naslov(prefiks, zadatak):
    return f"{prefiks}: {zadatak.sekcija} – {zadatak.posjeta.naziv_gostiju}"


def opis_zadatka(zadatak):
    p = zadatak.posjeta
    redovi = [f"Posjeta: {p.naziv_gostiju}, {_dt(p.datum_dolaska)} – {_dt(p.datum_odlaska)}"]
    if p.lokacija:
        redovi.append(f"Lokacija: {p.lokacija}")
    redovi.append(f"Rok: {_dt(zadatak.rok_od)} – {_dt(zadatak.rok_do)}")
    if zadatak.napomena_za_sekciju:
        redovi.append(f"Napomena: {zadatak.napomena_za_sekciju}")
    return "\n".join(redovi)


# --- Događaji --------------------------------------------------------------


def novi_zadatak(zadatak, tip=Tip.NOVA_POSJETA):
    """Nova posjeta ili sekcija dodana na posjetu → vođa te sekcije."""
    posalji(
        [zadatak.vodja],
        tip,
        _naslov("Novi zadatak", zadatak),
        opis_zadatka(zadatak),
        zadatak=zadatak,
    )


def preuzet_zadatak(zadatak):
    """Sekcija je dobila novog vođu, a s njom i ovaj otvoreni zadatak."""
    posalji(
        [zadatak.vodja],
        Tip.NOVA_SEKCIJA,
        _naslov("Preuzeli ste zadatak", zadatak),
        "Sekcija vam je dodijeljena, pa ovaj zadatak sada vodite vi.\n" + opis_zadatka(zadatak),
        zadatak=zadatak,
    )


def izmjena(zadatak, samo_rok, opis):
    """Izmjena posjete ili roka → vođa, koji mora ponovo odgovoriti."""
    posalji(
        [zadatak.vodja],
        Tip.IZMJENA_ROKA if samo_rok else Tip.IZMJENA_POSJETE,
        _naslov("Rok izmijenjen" if samo_rok else "Posjeta izmijenjena", zadatak),
        f"{opis} Molimo provjerite i odgovorite ponovo.\n" + opis_zadatka(zadatak),
        zadatak=zadatak,
    )


def otkazano(zadatak, cijela_posjeta, razlog=""):
    """Sekcija uklonjena ili posjeta otkazana → vođa."""
    tekst = "Zadatak više nije potreban."
    if razlog:
        tekst += f"\nRazlog: {razlog}"
    posalji(
        [zadatak.vodja],
        Tip.POSJETA_OTKAZANA if cijela_posjeta else Tip.SEKCIJA_UKLONJENA,
        _naslov("Posjeta otkazana" if cijela_posjeta else "Sekcija uklonjena s posjete", zadatak),
        tekst + "\n" + opis_zadatka(zadatak),
        zadatak=zadatak,
    )


def odgovor(zadatak, prvi_odgovor):
    """Vođa odgovorio ili promijenio odgovor → svi admini."""
    tekst = f"Vođa: {zadatak.odgovorio}"
    if zadatak.komentar:
        tekst += f"\nKomentar: {zadatak.komentar}"
    posalji(
        admini(),
        Tip.ODGOVOR if prvi_odgovor else Tip.PROMJENA_ODGOVORA,
        _naslov(zadatak.get_status_display(), zadatak),
        tekst + "\n" + opis_zadatka(zadatak),
        zadatak=zadatak,
    )


def podsjetnik(zadatak):
    """24h prije početka roka, ako zadatak još čeka → vođa."""
    posalji(
        [zadatak.vodja],
        Tip.PODSJETNIK,
        _naslov("Podsjetnik", zadatak),
        (
            f"Rok počinje {_dt(zadatak.rok_od)}"
            if zadatak.rok_od > timezone.now()
            else f"Rok je počeo {_dt(zadatak.rok_od)} i traje do {_dt(zadatak.rok_do)}"
        )
        + ", a odgovor još nije dat.\n"
        + opis_zadatka(zadatak),
        zadatak=zadatak,
    )


def kasnjenje(zadatak):
    """Rok je prošao bez završnog odgovora → vođa i svi admini."""
    posalji(
        [zadatak.vodja, *admini()],
        Tip.KASNJENJE,
        _naslov("Kasni", zadatak),
        f"Rok je istekao {_dt(zadatak.rok_do)}, a zadatak je i dalje "
        f"„{zadatak.get_status_display()}“.\n" + opis_zadatka(zadatak),
        zadatak=zadatak,
    )
