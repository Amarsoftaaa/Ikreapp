"""Poslovna logika posjeta i zadataka."""

from django.db import transaction
from django.utils import timezone

from notifikacije import servisi as obavijesti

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
            podsjetnik_poslan=obavijesti.podsjetnik_nepotreban(s["rok_od"]),
        )
        HistorijaZadatka.objects.create(
            zadatak=zadatak,
            korisnik=kreirao,
            akcija=HistorijaZadatka.Akcija.KREIRAN,
            novi_status=zadatak.status,
        )
        zadaci.append(zadatak)
        obavijesti.novi_zadatak(zadatak)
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
    obavijesti.odgovor(zadatak, prvi_odgovor=stari == Zadatak.Status.NA_CEKANJU)
    return True


# --- Izmjena i otkazivanje (faza 5) ----------------------------------------


class IzmjenaNijeMoguca(Exception):
    """Posjeta je otkazana ili završena. Poruka je za korisnika."""


POLJA_POSJETE = {
    "razlog": "razlog",
    "lokacija": "lokacija",
    "napomena": "napomena",
    "datum_dolaska": "dolazak",
    "datum_odlaska": "odlazak",
}


def _provjeri_izmjenjivost(posjeta):
    if posjeta.je_otkazana:
        raise IzmjenaNijeMoguca("Posjeta je otkazana.")
    if posjeta.je_zavrsena:
        raise IzmjenaNijeMoguca("Posjeta je završila i više se ne može mijenjati.")


def _vrati_na_cekanje(zadatak, korisnik, akcija, opis, rok_od, rok_do, napomena):
    """Zadatak ponovo čeka odgovor; stari odgovor ostaje samo u historiji."""
    stari = zadatak.status
    if (rok_od, rok_do) != (zadatak.rok_od, zadatak.rok_do):
        zadatak.podsjetnik_poslan = obavijesti.podsjetnik_nepotreban(rok_od)
        zadatak.kasnjenje_poslano = False
    zadatak.rok_od, zadatak.rok_do = rok_od, rok_do
    zadatak.napomena_za_sekciju = napomena
    zadatak.status = Zadatak.Status.NA_CEKANJU
    zadatak.izmijenjeno_oznaka = True
    zadatak.komentar = ""
    zadatak.odgovorio = None
    zadatak.odgovoreno_u = None
    zadatak.save()
    HistorijaZadatka.objects.create(
        zadatak=zadatak,
        korisnik=korisnik,
        akcija=akcija,
        stari_status=stari,
        novi_status=zadatak.status,
        komentar=opis,
    )


def _otkazi_zadatak(zadatak, korisnik, akcija, komentar=""):
    stari = zadatak.status
    zadatak.status = Zadatak.Status.OTKAZANO
    zadatak.izmijenjeno_oznaka = False
    zadatak.save()
    HistorijaZadatka.objects.create(
        zadatak=zadatak,
        korisnik=korisnik,
        akcija=akcija,
        stari_status=stari,
        novi_status=zadatak.status,
        komentar=komentar,
    )


def _novi_ili_ponovo_dodan(posjeta, sekcija, s, korisnik, postojeci=None):
    """Nova sekcija na posjeti. Ranije uklonjena sekcija vraća svoj stari zadatak."""
    vodja = sekcija.vodja if sekcija.ima_vodju else None
    if postojeci is None:
        zadatak = Zadatak.objects.create(
            posjeta=posjeta,
            sekcija=sekcija,
            vodja=vodja,
            rok_od=s["rok_od"],
            rok_do=s["rok_do"],
            napomena_za_sekciju=s.get("napomena", ""),
            podsjetnik_poslan=obavijesti.podsjetnik_nepotreban(s["rok_od"]),
        )
        opis = ""
    else:
        zadatak = postojeci
        zadatak.vodja = vodja
        zadatak.rok_od, zadatak.rok_do = s["rok_od"], s["rok_do"]
        zadatak.napomena_za_sekciju = s.get("napomena", "")
        zadatak.status = Zadatak.Status.NA_CEKANJU
        zadatak.komentar = ""
        zadatak.odgovorio = None
        zadatak.odgovoreno_u = None
        zadatak.izmijenjeno_oznaka = False
        zadatak.podsjetnik_poslan = obavijesti.podsjetnik_nepotreban(s["rok_od"])
        zadatak.kasnjenje_poslano = False
        zadatak.save()
        opis = "Sekcija ponovo dodana na posjetu."
    HistorijaZadatka.objects.create(
        zadatak=zadatak,
        korisnik=korisnik,
        akcija=HistorijaZadatka.Akcija.KREIRAN,
        stari_status=Zadatak.Status.OTKAZANO if postojeci else "",
        novi_status=zadatak.status,
        komentar=opis,
    )
    obavijesti.novi_zadatak(zadatak, obavijesti.Tip.NOVA_SEKCIJA)
    return zadatak


@transaction.atomic
def izmijeni_posjetu(posjeta, korisnik, podaci, gosti, sekcije):
    """
    Sprema izmjene posjete. Argumenti su isti kao za `kreiraj_posjetu`.

    - izmjena podataka posjete ili gostiju → svi aktivni zadaci na čekanje, "Izmijenjeno"
    - izmjena roka/napomene jedne sekcije → samo taj zadatak na čekanje
    - nova sekcija → novi zadatak; uklonjena sekcija → zadatak Otkazano

    Vraća dict s listama zadataka: `nove`, `izmijenjene`, `uklonjene`
    (za obavijesti u fazi 6). Sve prazno znači da izmjena nije bilo.
    """
    posjeta = Posjeta.objects.select_for_update().get(pk=posjeta.pk)
    _provjeri_izmjenjivost(posjeta)

    # 1. Podaci posjete i gosti
    promjene = [naziv for polje, naziv in POLJA_POSJETE.items() if getattr(posjeta, polje) != podaci[polje]]
    for polje in POLJA_POSJETE:
        setattr(posjeta, polje, podaci[polje])
    posjeta.save()

    def kao_n_torka(g):
        return (g["ime_i_prezime"], g.get("institucija", ""), g.get("funkcija", ""))

    stari_gosti = [kao_n_torka(vars(g)) for g in posjeta.gosti.all()]
    novi_gosti = [kao_n_torka(g) for g in gosti]
    if stari_gosti != novi_gosti:
        promjene.append("gosti")
        posjeta.gosti.all().delete()
        Gost.objects.bulk_create(
            Gost(posjeta=posjeta, ime_i_prezime=i, institucija=ins, funkcija=f)
            for i, ins, f in novi_gosti
        )

    # 2. Zadaci
    dogadjaji = {"nove": [], "izmijenjene": [], "uklonjene": []}
    postojeci = {z.sekcija_id: z for z in posjeta.zadaci.select_for_update()}
    izabrane = {sekcija.pk: (sekcija, s) for sekcija, s in sekcije}

    for sekcija_id, zadatak in postojeci.items():
        if zadatak.status == Zadatak.Status.OTKAZANO:
            continue
        if sekcija_id not in izabrane:
            _otkazi_zadatak(zadatak, korisnik, HistorijaZadatka.Akcija.SEKCIJA_UKLONJENA)
            obavijesti.otkazano(zadatak, cijela_posjeta=False)
            dogadjaji["uklonjene"].append(zadatak)
            continue

        _, s = izabrane[sekcija_id]
        napomena = s.get("napomena", "")
        promjene_zadatka = list(promjene)
        rok_promijenjen = (zadatak.rok_od, zadatak.rok_do) != (s["rok_od"], s["rok_do"])
        if rok_promijenjen:
            promjene_zadatka.append("rok")
        if zadatak.napomena_za_sekciju != napomena:
            promjene_zadatka.append("napomena za sekciju")
        if not promjene_zadatka:
            continue

        samo_rok = promjene_zadatka == ["rok"]
        _vrati_na_cekanje(
            zadatak,
            korisnik,
            HistorijaZadatka.Akcija.IZMJENA_ROKA if samo_rok else HistorijaZadatka.Akcija.IZMJENA_POSJETE,
            "Izmijenjeno: " + ", ".join(promjene_zadatka) + ".",
            s["rok_od"],
            s["rok_do"],
            napomena,
        )
        obavijesti.izmjena(zadatak, samo_rok, "Izmijenjeno: " + ", ".join(promjene_zadatka) + ".")
        dogadjaji["izmijenjene"].append(zadatak)

    for sekcija_id, (sekcija, s) in izabrane.items():
        stari = postojeci.get(sekcija_id)
        if stari is None or stari.status == Zadatak.Status.OTKAZANO:
            dogadjaji["nove"].append(_novi_ili_ponovo_dodan(posjeta, sekcija, s, korisnik, stari))

    return dogadjaji


@transaction.atomic
def otkazi_posjetu(posjeta, korisnik, razlog=""):
    """Posjeta postaje Otkazana, a svi njeni zadaci Otkazano. Vraća otkazane zadatke."""
    posjeta = Posjeta.objects.select_for_update().get(pk=posjeta.pk)
    _provjeri_izmjenjivost(posjeta)

    posjeta.status = Posjeta.Status.OTKAZANA
    posjeta.otkazana_u = timezone.now()
    posjeta.otkazao = korisnik
    posjeta.save()

    otkazani = []
    for zadatak in posjeta.zadaci.select_for_update().exclude(status=Zadatak.Status.OTKAZANO):
        _otkazi_zadatak(zadatak, korisnik, HistorijaZadatka.Akcija.POSJETA_OTKAZANA, razlog.strip())
        obavijesti.otkazano(zadatak, cijela_posjeta=True, razlog=razlog.strip())
        otkazani.append(zadatak)
    return otkazani
