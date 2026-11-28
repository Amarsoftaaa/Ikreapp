"""Faza 5: izmjena i otkazivanje posjete, dodavanje i uklanjanje sekcija."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from korisnici import servisi as korisnici_servisi
from korisnici.models import Korisnik, Sekcija
from posjete import servisi
from posjete.models import HistorijaZadatka, Posjeta, Zadatak

pytestmark = pytest.mark.django_db
Akcija = HistorijaZadatka.Akcija


def dt(vrijeme):
    return timezone.localtime(vrijeme).strftime("%Y-%m-%dT%H:%M")


@pytest.fixture
def sekcije(vodja):
    kolaci = Sekcija.objects.get(naziv="Kolači")
    hotel = Sekcija.objects.get(naziv="Hotel")
    korisnici_servisi.postavi_sekcije_vodje(vodja, [kolaci, hotel])
    kolaci.refresh_from_db()
    hotel.refresh_from_db()
    return {"kolaci": kolaci, "hotel": hotel, "prevoz": Sekcija.objects.get(naziv="Prevoz")}


@pytest.fixture
def posjeta(admin, sekcije):
    dolazak = (timezone.now() + timedelta(days=5)).replace(second=0, microsecond=0)
    rok = {"rok_od": dolazak - timedelta(days=2), "rok_do": dolazak - timedelta(days=1), "napomena": ""}
    return servisi.kreiraj_posjetu(
        admin,
        {"razlog": "Sastanak", "lokacija": "Sala", "napomena": "",
         "datum_dolaska": dolazak, "datum_odlaska": dolazak + timedelta(hours=3)},
        [{"ime_i_prezime": "Amra Gost", "institucija": "", "funkcija": ""}],
        [(sekcije["kolaci"], dict(rok)), (sekcije["hotel"], dict(rok))],
    )


def podaci_iz(posjeta, oznacene=None, **izmjene):
    """POST podaci forme za izmjenu, popunjeni trenutnim stanjem posjete."""
    zadaci = {z.sekcija_id: z for z in posjeta.zadaci.all() if z.status != "OTKAZANO"}
    gosti = list(posjeta.gosti.all())
    data = {
        "razlog": posjeta.razlog,
        "lokacija": posjeta.lokacija,
        "napomena": posjeta.napomena,
        "datum_dolaska": dt(posjeta.datum_dolaska),
        "datum_odlaska": dt(posjeta.datum_odlaska),
        "gosti-TOTAL_FORMS": str(len(gosti)),
        "gosti-INITIAL_FORMS": str(len(gosti)),
        "gosti-MIN_NUM_FORMS": "1",
        "gosti-MAX_NUM_FORMS": "1000",
    }
    for i, g in enumerate(gosti):
        data[f"gosti-{i}-ime_i_prezime"] = g.ime_i_prezime
        data[f"gosti-{i}-institucija"] = g.institucija
        data[f"gosti-{i}-funkcija"] = g.funkcija
    for sid, z in (oznacene if oznacene is not None else zadaci).items():
        data[f"sekcija-{sid}-ukljucena"] = "on"
        data[f"sekcija-{sid}-rok_od"] = dt(z.rok_od)
        data[f"sekcija-{sid}-rok_do"] = dt(z.rok_do)
        data[f"sekcija-{sid}-napomena"] = z.napomena_za_sekciju
    data.update(izmjene)
    return data


def izmijeni(klijent, posjeta, data):
    return klijent.post(reverse("posjete:izmjena", args=[posjeta.pk]), data)


def zadatak(posjeta, sekcija):
    return Zadatak.objects.get(posjeta=posjeta, sekcija=sekcija)


# --- Izmjena ---------------------------------------------------------------


def test_forma_za_izmjenu_je_popunjena(admin_klijent, posjeta, sekcije):
    o = admin_klijent.get(reverse("posjete:izmjena", args=[posjeta.pk]))
    assert o.status_code == 200
    html = o.content.decode()
    assert "Amra Gost" in html and "Izmjena posjete" in html
    forme = {f.sekcija.naziv: f for f in o.context["sekcije_forme"]}
    assert forme["Kolači"].initial["ukljucena"] and not forme["Prevoz"].initial


def test_bez_izmjena_nista_se_ne_mijenja(admin_klijent, vodja, posjeta, sekcije):
    servisi.odgovori(zadatak(posjeta, sekcije["kolaci"]), vodja, "OBAVLJENO", "ok")
    o = izmijeni(admin_klijent, posjeta, podaci_iz(posjeta))
    assert o.status_code == 302
    z = zadatak(posjeta, sekcije["kolaci"])
    assert z.status == "OBAVLJENO" and not z.izmijenjeno_oznaka


def test_izmjena_razloga_vraca_sve_zadatke(admin_klijent, admin, vodja, posjeta, sekcije):
    servisi.odgovori(zadatak(posjeta, sekcije["kolaci"]), vodja, "OBAVLJENO", "gotovo")
    servisi.odgovori(zadatak(posjeta, sekcije["hotel"]), vodja, "U_PROCESU")
    izmijeni(admin_klijent, posjeta, podaci_iz(posjeta, razlog="Novi razlog"))

    posjeta.refresh_from_db()
    assert posjeta.razlog == "Novi razlog"
    for s in ("kolaci", "hotel"):
        z = zadatak(posjeta, sekcije[s])
        assert z.status == "NA_CEKANJU" and z.izmijenjeno_oznaka
        assert z.komentar == "" and z.odgovorio is None
        h = z.historija.first()
        assert h.akcija == Akcija.IZMJENA_POSJETE and h.korisnik == admin
        assert "razlog" in h.komentar
    # stari odgovor ostaje u historiji
    assert zadatak(posjeta, sekcije["kolaci"]).historija.filter(komentar="gotovo").exists()


def test_izmjena_gostiju_vraca_zadatke(admin_klijent, posjeta, sekcije):
    data = podaci_iz(posjeta)
    data.update({"gosti-TOTAL_FORMS": "2", "gosti-1-ime_i_prezime": "Novi Gost",
                 "gosti-1-institucija": "", "gosti-1-funkcija": ""})
    izmijeni(admin_klijent, posjeta, data)
    assert [g.ime_i_prezime for g in posjeta.gosti.all()] == ["Amra Gost", "Novi Gost"]
    assert "gosti" in zadatak(posjeta, sekcije["kolaci"]).historija.first().komentar


def test_izmjena_roka_vraca_samo_tu_sekciju(admin_klijent, vodja, posjeta, sekcije):
    for s in ("kolaci", "hotel"):
        servisi.odgovori(zadatak(posjeta, sekcije[s]), vodja, "OBAVLJENO")
    Zadatak.objects.filter(posjeta=posjeta).update(podsjetnik_poslan=True)
    kolaci = zadatak(posjeta, sekcije["kolaci"])
    novi_rok = kolaci.rok_do + timedelta(hours=2)
    izmijeni(admin_klijent, posjeta,
             podaci_iz(posjeta, **{f"sekcija-{sekcije['kolaci'].pk}-rok_do": dt(novi_rok)}))

    kolaci.refresh_from_db()
    assert kolaci.status == "NA_CEKANJU" and kolaci.izmijenjeno_oznaka
    assert kolaci.rok_do == novi_rok and not kolaci.podsjetnik_poslan
    assert kolaci.historija.first().akcija == Akcija.IZMJENA_ROKA
    hotel = zadatak(posjeta, sekcije["hotel"])
    assert hotel.status == "OBAVLJENO" and hotel.podsjetnik_poslan


def test_izmjena_napomene_sekcije(admin_klijent, posjeta, sekcije):
    izmijeni(admin_klijent, posjeta,
             podaci_iz(posjeta, **{f"sekcija-{sekcije['hotel'].pk}-napomena": "Dvije sobe"}))
    hotel = zadatak(posjeta, sekcije["hotel"])
    assert hotel.napomena_za_sekciju == "Dvije sobe" and hotel.izmijenjeno_oznaka
    assert not zadatak(posjeta, sekcije["kolaci"]).izmijenjeno_oznaka


def test_odgovor_poslije_izmjene_skida_oznaku(admin_klijent, vodja, posjeta, sekcije):
    izmijeni(admin_klijent, posjeta, podaci_iz(posjeta, napomena="Nova napomena"))
    z = zadatak(posjeta, sekcije["kolaci"])
    servisi.odgovori(z, vodja, "OBAVLJENO")
    z.refresh_from_db()
    assert not z.izmijenjeno_oznaka


# --- Dodavanje i uklanjanje sekcija ----------------------------------------


def test_dodavanje_sekcije(admin_klijent, vodja, posjeta, sekcije):
    servisi.odgovori(zadatak(posjeta, sekcije["kolaci"]), vodja, "OBAVLJENO")
    kolaci = zadatak(posjeta, sekcije["kolaci"])
    oznacene = {z.sekcija_id: z for z in posjeta.zadaci.all()}
    # Prevoz dobija isti rok kao Kolači
    oznacene[sekcije["prevoz"].pk] = kolaci
    o = izmijeni(admin_klijent, posjeta, podaci_iz(posjeta, oznacene))
    assert o.status_code == 302

    prevoz = zadatak(posjeta, sekcije["prevoz"])
    assert prevoz.status == "NA_CEKANJU" and prevoz.vodja is None
    assert prevoz.historija.get().akcija == Akcija.KREIRAN
    # ostale sekcije nisu dirane
    assert zadatak(posjeta, sekcije["kolaci"]).status == "OBAVLJENO"


def test_uklanjanje_sekcije_otkazuje_zadatak(admin_klijent, posjeta, sekcije):
    kolaci = zadatak(posjeta, sekcije["kolaci"])
    izmijeni(admin_klijent, posjeta, podaci_iz(posjeta, {kolaci.sekcija_id: kolaci}))
    hotel = zadatak(posjeta, sekcije["hotel"])
    assert hotel.status == "OTKAZANO"
    assert hotel.historija.first().akcija == Akcija.SEKCIJA_UKLONJENA
    assert zadatak(posjeta, sekcije["kolaci"]).status == "NA_CEKANJU"
    assert not zadatak(posjeta, sekcije["kolaci"]).izmijenjeno_oznaka


def test_ponovno_dodavanje_uklonjene_sekcije(admin_klijent, posjeta, sekcije):
    kolaci = zadatak(posjeta, sekcije["kolaci"])
    hotel = zadatak(posjeta, sekcije["hotel"])
    izmijeni(admin_klijent, posjeta, podaci_iz(posjeta, {kolaci.sekcija_id: kolaci}))
    izmijeni(admin_klijent, posjeta,
             podaci_iz(posjeta, {kolaci.sekcija_id: kolaci, hotel.sekcija_id: hotel}))
    hotel.refresh_from_db()
    assert hotel.status == "NA_CEKANJU"
    assert Zadatak.objects.filter(posjeta=posjeta).count() == 2  # isti zadatak, ne novi
    assert hotel.historija.first().komentar == "Sekcija ponovo dodana na posjetu."


def test_ne_mogu_se_ukloniti_sve_sekcije(admin_klijent, posjeta):
    o = izmijeni(admin_klijent, posjeta, podaci_iz(posjeta, {}))
    assert o.status_code == 200 and "barem jednu sekciju" in o.content.decode()


def test_skracen_odlazak_ne_smije_biti_prije_roka(admin_klijent, posjeta, sekcije):
    kolaci = zadatak(posjeta, sekcije["kolaci"])
    data = podaci_iz(posjeta, datum_dolaska=dt(kolaci.rok_do - timedelta(hours=5)),
                     datum_odlaska=dt(kolaci.rok_do - timedelta(hours=1)))
    o = izmijeni(admin_klijent, posjeta, data)
    assert o.status_code == 200 and "poslije odlaska" in o.content.decode()


# --- Otkazivanje -----------------------------------------------------------


def test_otkazivanje(admin_klijent, admin, vodja, posjeta, sekcije):
    servisi.odgovori(zadatak(posjeta, sekcije["kolaci"]), vodja, "OBAVLJENO")
    assert admin_klijent.get(reverse("posjete:otkazivanje", args=[posjeta.pk])).status_code == 200
    o = admin_klijent.post(reverse("posjete:otkazivanje", args=[posjeta.pk]), {"razlog": "Odgođeno"})
    assert o.status_code == 302

    posjeta.refresh_from_db()
    assert posjeta.je_otkazana and posjeta.otkazao == admin and posjeta.otkazana_u
    for z in posjeta.zadaci.all():
        assert z.status == "OTKAZANO"
        h = z.historija.first()
        assert h.akcija == Akcija.POSJETA_OTKAZANA and h.komentar == "Odgođeno"


def test_otkazana_posjeta_se_ne_mijenja(admin_klijent, admin, vodja, posjeta, sekcije):
    servisi.otkazi_posjetu(posjeta, admin)
    o = izmijeni(admin_klijent, posjeta, podaci_iz(posjeta, razlog="x"))
    assert o.status_code == 302
    posjeta.refresh_from_db()
    assert posjeta.razlog == "Sastanak"
    with pytest.raises(servisi.IzmjenaNijeMoguca):
        servisi.otkazi_posjetu(posjeta, admin)
    with pytest.raises(servisi.OdgovorNijeMoguc):
        servisi.odgovori(zadatak(posjeta, sekcije["kolaci"]), vodja, "OBAVLJENO")


def test_zavrsena_posjeta_se_ne_mijenja_ni_otkazuje(admin_klijent, admin, posjeta):
    Posjeta.objects.filter(pk=posjeta.pk).update(
        datum_dolaska=timezone.now() - timedelta(days=2),
        datum_odlaska=timezone.now() - timedelta(days=1),
    )
    posjeta.refresh_from_db()
    with pytest.raises(servisi.IzmjenaNijeMoguca):
        servisi.izmijeni_posjetu(posjeta, admin, {}, [], [])
    o = admin_klijent.post(reverse("posjete:otkazivanje", args=[posjeta.pk]))
    assert o.status_code == 302
    posjeta.refresh_from_db()
    assert not posjeta.je_otkazana


def test_otkazana_posjeta_ide_u_historiju_vodje(client, admin, vodja, posjeta):
    servisi.otkazi_posjetu(posjeta, admin)
    client.force_login(vodja)
    assert len(client.get(reverse("posjete:historija")).context["stranica"]) == 1
    assert not client.get(reverse("posjete:moje_obaveze"), {"status": "sve"}).context["zadaci"]


@pytest.mark.parametrize("ime", ["posjete:izmjena", "posjete:otkazivanje"])
def test_vodja_ne_moze_mijenjati_ni_otkazati(vodja_klijent, posjeta, ime):
    assert vodja_klijent.get(reverse(ime, args=[posjeta.pk])).status_code == 403
    assert vodja_klijent.post(reverse(ime, args=[posjeta.pk])).status_code == 403


def test_drugi_admin_moze_mijenjati(client, posjeta):
    drugi = Korisnik.objects.create_superuser(email="a2@ikre.ba", password="x", ime_i_prezime="Drugi")
    client.force_login(drugi)
    izmijeni(client, posjeta, podaci_iz(posjeta, lokacija="Mala sala"))
    posjeta.refresh_from_db()
    assert posjeta.lokacija == "Mala sala"
