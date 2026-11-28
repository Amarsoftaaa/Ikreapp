"""Poslovna logika posjeta i zadataka."""

from django.db import transaction
from django.utils import timezone

from .models import Gost, HistorijaZadatka, Posjeta, Zadatak


@transaction.atomic
def kreiraj_posjetu(kreirao, podaci, gosti, sekcije):
    """
    Sprema posjetu, goste i po jedan zadatak za svaku izabranu sekciju.

    - `podaci`: polja posjete (razlog, lokacija, datumi, napomena)
    - `gosti`: lista dict-ova (ime_i_prezime, institucija, funkcija)
    - `sekcije`: lista parova (sekcija, {"rok_od", "rok_do", "napomena"})

    Zadatak dobija trenutnog vođu sekcije. Ako sekcija nema aktivnog vođu,
    zadatak čeka bez vođe dok ga admin ne dodijeli (tada ga vođa preuzima).
    """
    posjeta = Posjeta.objects.create(kreirao=kreirao, **podaci)

    Gost.objects.bulk_create(
        Gost(
            posjeta=posjeta,
            ime_i_prezime=g["ime_i_prezime"],
            institucija=g.get("institucija", ""),
            funkcija=g.get("funkcija", ""),
        )
        for g in gosti
    )

    zadaci = []
    for sekcija, s in sekcije:
        zadatak = Zadatak.objects.create(
            posjeta=posjeta,
            sekcija=sekcija,
            vodja=sekcija.vodja if sekcija.ima_vodju else None,
            rok_od=s["rok_od"],
            rok_do=s["rok_do"],
            napomena_za_sekciju=s.get("napomena", ""),
        )
        HistorijaZadatka.objects.create(
            zadatak=zadatak,
            korisnik=kreirao,
            akcija=HistorijaZadatka.Akcija.KREIRAN,
            novi_status=zadatak.status,
        )
        zadaci.append(zadatak)

    # TODO (faza 6): email i notifikacija vođi svakog zadatka.
    return posjeta


class OdgovorNijeMoguc(Exception):
    """Vođa ne smije (više) odgovoriti na ovaj zadatak. Poruka je za korisnika."""


@transaction.atomic
def odgovori(zadatak, vodja, status, komentar=""):
    """
    Vođa odgovara na zadatak: Obavljeno, U procesu ili Nije obavljeno.

    Odgovor se može mijenjati u bilo kom smjeru dok posjeta ne završi.
    Svaki odgovor i svaka promjena ulaze u historiju. Vraća True ako je
    nešto promijenjeno (isti status i komentar ponovo ne prave zapis).
    """
    zadatak = (
        Zadatak.objects.select_for_update().select_related("posjeta").get(pk=zadatak.pk)
    )
    if zadatak.vodja_id != vodja.pk:
        raise OdgovorNijeMoguc("Ovo nije zadatak vaše sekcije.")
    if status not in Zadatak.ODGOVORI:
        raise OdgovorNijeMoguc("Nepoznat odgovor.")
    if zadatak.status == Zadatak.Status.OTKAZANO:
        raise OdgovorNijeMoguc("Zadatak je otkazan.")
    if zadatak.posjeta.je_otkazana:
        raise OdgovorNijeMoguc("Posjeta je otkazana.")
    if zadatak.posjeta.je_zavrsena:
        raise OdgovorNijeMoguc("Posjeta je završila – odgovor je zaključan.")

    komentar = komentar.strip()
    if status == zadatak.status and komentar == zadatak.komentar:
        return False

    stari = zadatak.status
    zadatak.status = status
    zadatak.komentar = komentar
    zadatak.odgovorio = vodja
    zadatak.odgovoreno_u = timezone.now()
    zadatak.izmijenjeno_oznaka = False  # vođa je vidio izmjenu i odgovorio
    zadatak.save()

    HistorijaZadatka.objects.create(
        zadatak=zadatak,
        korisnik=vodja,
        akcija=(
            HistorijaZadatka.Akcija.ODGOVOR
            if stari == Zadatak.Status.NA_CEKANJU
            else HistorijaZadatka.Akcija.PROMJENA_ODGOVORA
        ),
        stari_status=stari,
        novi_status=status,
        komentar=komentar,
    )
    # TODO (faza 6): obavijest svim adminima.
    return True
