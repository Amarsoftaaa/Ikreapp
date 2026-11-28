from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from korisnici import servisi as korisnici_servisi
from korisnici.models import Korisnik, Sekcija
from posjete.models import HistorijaZadatka, Posjeta, Zadatak

pytestmark = pytest.mark.django_db


def dt(delta):
    """Vrijeme pomjereno od sada, u formatu koji salje <input type=datetime-local>."""
    return timezone.localtime(timezone.now() + delta).strftime("%Y-%m-%dT%H:%M")


def podaci_forme(sekcije=(), gosti=("Gost Jedan",), **izmjene):
    """POST podaci forme za novu posjetu. `sekcije` je lista Sekcija koje su oznacene."""
    data = {
        "razlog": "Službena posjeta",
        "lokacija": "Velika sala",
        "datum_dolaska": dt(timedelta(days=3)),
        "datum_odlaska": dt(timedelta(days=3, hours=4)),
        "napomena": "",
        "gosti-TOTAL_FORMS": str(len(gosti)),
        "gosti-INITIAL_FORMS": "0",
        "gosti-MIN_NUM_FORMS": "1",
        "gosti-MAX_NUM_FORMS": "1000",
    }
    for i, ime in enumerate(gosti):
        data[f"gosti-{i}-ime_i_prezime"] = ime
        data[f"gosti-{i}-institucija"] = "Ministarstvo"
    for s in sekcije:
        data[f"sekcija-{s.pk}-ukljucena"] = "on"
        data[f"sekcija-{s.pk}-rok_od"] = dt(timedelta(days=2))
        data[f"sekcija-{s.pk}-rok_do"] = dt(timedelta(days=3))
        data[f"sekcija-{s.pk}-napomena"] = f"Napomena za {s.naziv}"
    data.update(izmjene)
    return data


@pytest.fixture
def kolaci(vodja):
    s = Sekcija.objects.get(naziv="Kolači")
    korisnici_servisi.dodijeli_vodju(s, vodja)
    return s


@pytest.fixture
def prevoz():
    return Sekcija.objects.get(naziv="Prevoz")  # nema vođu


# --- Kreiranje -------------------------------------------------------------


def test_admin_kreira_posjetu_i_nastaju_zadaci(admin_klijent, admin, vodja, kolaci, prevoz):
    odgovor = admin_klijent.post(
        reverse("posjete:nova"),
        podaci_forme([kolaci, prevoz], gosti=("Amra Gost", "Edin Gost")),
    )
    posjeta = Posjeta.objects.get()
    assert odgovor.status_code == 302
    assert odgovor.url == posjeta.get_absolute_url()
    assert posjeta.kreirao == admin
    assert [g.ime_i_prezime for g in posjeta.gosti.all()] == ["Amra Gost", "Edin Gost"]
    assert posjeta.naziv_gostiju == "Amra Gost i još 1"

    zadaci = {z.sekcija.naziv: z for z in posjeta.zadaci.all()}
    assert set(zadaci) == {"Kolači", "Prevoz"}
    assert zadaci["Kolači"].vodja == vodja
    assert zadaci["Kolači"].status == Zadatak.Status.NA_CEKANJU
    assert zadaci["Kolači"].napomena_za_sekciju == "Napomena za Kolači"
    assert zadaci["Prevoz"].vodja is None  # čeka dodjelu vođe

    h = zadaci["Kolači"].historija.get()
    assert h.akcija == HistorijaZadatka.Akcija.KREIRAN and h.korisnik == admin


def test_neoznacene_sekcije_ne_prave_zadatak(admin_klijent, kolaci):
    admin_klijent.post(reverse("posjete:nova"), podaci_forme([kolaci]))
    assert Zadatak.objects.count() == 1


def test_zadatak_bez_vodje_preuzima_novi_vodja(admin_klijent, prevoz):
    admin_klijent.post(reverse("posjete:nova"), podaci_forme([prevoz]))
    novi = Korisnik.objects.create_user(email="p@ikre.ba", ime_i_prezime="Prevoznik")
    korisnici_servisi.dodijeli_vodju(prevoz, novi)
    assert Zadatak.objects.get().vodja == novi


def test_obrisani_gost_se_ne_sprema(admin_klijent, kolaci):
    data = podaci_forme([kolaci], gosti=("Ostaje", "Briše se"))
    data["gosti-1-DELETE"] = "on"
    admin_klijent.post(reverse("posjete:nova"), data)
    assert [g.ime_i_prezime for g in Posjeta.objects.get().gosti.all()] == ["Ostaje"]


# --- Validacija ------------------------------------------------------------


def greske(odgovor):
    assert odgovor.status_code == 200, "forma je trebala biti odbijena"
    assert not Posjeta.objects.exists()
    return odgovor.content.decode()


def test_treba_barem_jedna_sekcija(admin_klijent):
    html = greske(admin_klijent.post(reverse("posjete:nova"), podaci_forme([])))
    assert "Označite barem jednu sekciju" in html


def test_treba_barem_jedan_gost(admin_klijent, kolaci):
    data = podaci_forme([kolaci])
    data["gosti-0-DELETE"] = "on"
    html = greske(admin_klijent.post(reverse("posjete:nova"), data))
    assert "barem jednog gosta" in html


def test_odlazak_poslije_dolaska(admin_klijent, kolaci):
    data = podaci_forme([kolaci], datum_odlaska=dt(timedelta(days=2)))
    assert "Odlazak mora biti poslije dolaska" in greske(admin_klijent.post(reverse("posjete:nova"), data))


def test_zavrsena_posjeta_se_ne_moze_najaviti(admin_klijent, kolaci):
    data = podaci_forme(
        [kolaci], datum_dolaska=dt(timedelta(days=-2)), datum_odlaska=dt(timedelta(days=-1))
    )
    assert "već završila" in greske(admin_klijent.post(reverse("posjete:nova"), data))


def test_oznacena_sekcija_trazi_rok(admin_klijent, kolaci):
    data = podaci_forme([kolaci])
    data[f"sekcija-{kolaci.pk}-rok_do"] = ""
    assert "do kada sekcija mora završiti" in greske(admin_klijent.post(reverse("posjete:nova"), data))


def test_rok_do_nije_prije_rok_od(admin_klijent, kolaci):
    data = podaci_forme([kolaci])
    data[f"sekcija-{kolaci.pk}-rok_od"] = dt(timedelta(days=3))
    data[f"sekcija-{kolaci.pk}-rok_do"] = dt(timedelta(days=2))
    assert "ne može biti prije roka od" in greske(admin_klijent.post(reverse("posjete:nova"), data))


def test_rok_ne_smije_biti_poslije_odlaska(admin_klijent, kolaci):
    data = podaci_forme([kolaci])
    data[f"sekcija-{kolaci.pk}-rok_do"] = dt(timedelta(days=5))
    assert "poslije odlaska" in greske(admin_klijent.post(reverse("posjete:nova"), data))


def test_neoznacena_sekcija_s_losim_rokom_ne_smeta(admin_klijent, kolaci, prevoz):
    data = podaci_forme([kolaci])
    data[f"sekcija-{prevoz.pk}-rok_od"] = "nije datum"
    assert admin_klijent.post(reverse("posjete:nova"), data).status_code == 302


# --- Pristup ---------------------------------------------------------------


@pytest.mark.parametrize("ime", ["posjete:lista", "posjete:nova"])
def test_vodja_ne_moze_kreirati_ni_vidjeti_sve_posjete(vodja_klijent, ime):
    assert vodja_klijent.get(reverse(ime)).status_code == 403


@pytest.fixture
def posjeta(admin, vodja, kolaci, prevoz):
    klijent = Client()  # zaseban klijent, da ne odjavi `client` iz testa
    klijent.force_login(admin)
    klijent.post(reverse("posjete:nova"), podaci_forme([kolaci, prevoz]))
    return Posjeta.objects.get()


def test_vodja_vidi_samo_svoj_zadatak(client, vodja, posjeta):
    client.force_login(vodja)
    odgovor = client.get(posjeta.get_absolute_url())
    assert odgovor.status_code == 200
    assert [z.sekcija.naziv for z in odgovor.context["zadaci"]] == ["Kolači"]

    tudji = posjeta.zadaci.get(sekcija__naziv="Prevoz")
    assert client.get(tudji.get_absolute_url()).status_code == 404
    svoj = posjeta.zadaci.get(sekcija__naziv="Kolači")
    assert client.get(svoj.get_absolute_url()).status_code == 200


def test_vodja_bez_zadatka_ne_vidi_posjetu(client, posjeta):
    drugi = Korisnik.objects.create_user(email="d@ikre.ba", password="x", ime_i_prezime="Drugi")
    client.force_login(drugi)
    assert client.get(posjeta.get_absolute_url()).status_code == 404


def test_admin_vidi_sve(admin_klijent, posjeta):
    odgovor = admin_klijent.get(posjeta.get_absolute_url())
    assert len(odgovor.context["zadaci"]) == 2
    for z in posjeta.zadaci.all():
        assert admin_klijent.get(z.get_absolute_url()).status_code == 200


def test_stranice_se_otvaraju(admin_klijent, posjeta):
    for url in [reverse("pocetna"), reverse("posjete:lista"), reverse("posjete:nova")]:
        assert admin_klijent.get(url).status_code == 200


def test_vodja_vidi_zadatak_na_pocetnoj(client, vodja, posjeta):
    client.force_login(vodja)
    odgovor = client.get(reverse("pocetna"))
    assert [z.sekcija.naziv for z in odgovor.context["zadaci"]] == ["Kolači"]
