"""Faza 3: početna, Moje obaveze, Historija, Upiti, kalendar."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from korisnici import servisi as korisnici_servisi
from korisnici.models import Korisnik, Sekcija
from posjete import servisi, upiti
from posjete.models import Posjeta, Zadatak

pytestmark = pytest.mark.django_db

SADA = timezone.now


def posjeta(kreirao, gost="Gost", za=timedelta(days=3), trajanje=timedelta(hours=4),
            sekcije=(), razlog="Sastanak", rok_do_za=None):
    """Kreira posjetu direktno kroz servis; `sekcije` su Sekcija objekti."""
    dolazak = SADA() + za
    rok_do = SADA() + rok_do_za if rok_do_za is not None else dolazak
    return servisi.kreiraj_posjetu(
        kreirao,
        {"razlog": razlog, "lokacija": "", "napomena": "",
         "datum_dolaska": dolazak, "datum_odlaska": dolazak + trajanje},
        [{"ime_i_prezime": gost, "institucija": "Općina Centar"}],
        [(s, {"rok_od": min(rok_do, dolazak) - timedelta(days=1), "rok_do": rok_do}) for s in sekcije],
    )


def zavrsi(p):
    Posjeta.objects.filter(pk=p.pk).update(
        datum_dolaska=SADA() - timedelta(days=2), datum_odlaska=SADA() - timedelta(days=1)
    )


@pytest.fixture
def kolaci(vodja):
    s = Sekcija.objects.get(naziv="Kolači")
    korisnici_servisi.dodijeli_vodju(s, vodja)
    return s


@pytest.fixture
def hotel(vodja):
    s = Sekcija.objects.get(naziv="Hotel")
    korisnici_servisi.dodijeli_vodju(s, vodja)
    return s


@pytest.fixture
def prevoz():
    return Sekcija.objects.get(naziv="Prevoz")


# --- Brojke ----------------------------------------------------------------


def test_brojke(admin, vodja, kolaci, hotel, prevoz):
    p1 = posjeta(admin, sekcije=[kolaci, hotel, prevoz])
    posjeta(admin, sekcije=[kolaci], rok_do_za=timedelta(hours=-1), za=timedelta(hours=5))  # kasni
    z_hotel = p1.zadaci.get(sekcija=hotel)
    servisi.odgovori(z_hotel, vodja, "NIJE_OBAVLJENO", "nema soba")
    servisi.odgovori(p1.zadaci.get(sekcija=kolaci), vodja, "U_PROCESU")

    sve = upiti.brojke(upiti.aktivni_zadaci())
    assert sve == {"na_cekanju": 2, "u_procesu": 1, "kasni": 1, "nije_obavljeno": 1}
    moje = upiti.brojke(upiti.aktivni_zadaci().filter(vodja=vodja))
    assert moje == {"na_cekanju": 1, "u_procesu": 1, "kasni": 1, "nije_obavljeno": 1}


def test_zavrsene_i_otkazane_ne_ulaze_u_brojke(admin, kolaci):
    zavrsi(posjeta(admin, sekcije=[kolaci]))
    p = posjeta(admin, sekcije=[kolaci])
    Posjeta.objects.filter(pk=p.pk).update(status=Posjeta.Status.OTKAZANA)
    assert upiti.brojke(upiti.aktivni_zadaci())["na_cekanju"] == 0


def test_pocetna_admin_i_vodja(client, admin, vodja, kolaci, prevoz):
    posjeta(admin, gost="Za vođu", sekcije=[kolaci])
    posjeta(admin, gost="Samo prevoz", sekcije=[prevoz])

    client.force_login(admin)
    o = client.get(reverse("pocetna"))
    assert o.context["brojke"]["na_cekanju"] == 2
    assert len(o.context["nadolazece"]) == 2

    client.force_login(vodja)
    o = client.get(reverse("pocetna"))
    assert o.context["brojke"]["na_cekanju"] == 1
    assert [p.naziv_gostiju for p in o.context["nadolazece"]] == ["Za vođu"]


# --- Moje obaveze ----------------------------------------------------------


def test_moje_obaveze_filteri(client, admin, vodja, kolaci, hotel, prevoz):
    p = posjeta(admin, sekcije=[kolaci, hotel, prevoz])
    servisi.odgovori(p.zadaci.get(sekcija=hotel), vodja, "OBAVLJENO")
    client.force_login(vodja)
    url = reverse("posjete:moje_obaveze")

    def sekcije(**parametri):
        return sorted(z.sekcija.naziv for z in client.get(url, parametri).context["zadaci"])

    assert sekcije() == ["Kolači"]  # zadano: otvoreni; Prevoz nije njegov
    assert sekcije(status="obavljeno") == ["Hotel"]
    assert sekcije(status="sve") == ["Hotel", "Kolači"]
    assert sekcije(status="sve", sekcija=hotel.pk) == ["Hotel"]
    assert sekcije(status="nepostojeci") == ["Kolači"]
    brojevi = {k: b for k, _, b in client.get(url).context["filteri"]}
    assert brojevi["otvoreni"] == 1 and brojevi["obavljeno"] == 1 and brojevi["sve"] == 2


def test_moje_obaveze_bez_zavrsenih(client, admin, vodja, kolaci):
    zavrsi(posjeta(admin, sekcije=[kolaci]))
    client.force_login(vodja)
    assert not client.get(reverse("posjete:moje_obaveze"), {"status": "sve"}).context["zadaci"]


def test_odgovor_s_kartice(client, admin, vodja, kolaci):
    z = posjeta(admin, sekcije=[kolaci]).zadaci.get()
    client.force_login(vodja)
    o = client.post(
        z.get_absolute_url(),
        {"status": "OBAVLJENO", "komentar": "Gotovo", "prikaz": "kartica"},
        HTTP_HX_REQUEST="true",
    )
    html = o.content.decode()
    assert f'id="obaveza-{z.pk}"' in html and "<html" not in html
    assert "Odgovor je spremljen" in html
    z.refresh_from_db()
    assert z.status == "OBAVLJENO"


def test_greska_s_kartice_ostaje_na_kartici(client, admin, vodja, kolaci):
    z = posjeta(admin, sekcije=[kolaci]).zadaci.get()
    client.force_login(vodja)
    o = client.post(
        z.get_absolute_url(),
        {"status": "NIJE_OBAVLJENO", "komentar": "", "prikaz": "kartica"},
        HTTP_HX_REQUEST="true",
    )
    assert "zašto zadatak nije obavljen" in o.content.decode()


@pytest.mark.parametrize("ime", ["posjete:moje_obaveze", "posjete:historija"])
def test_admin_nema_vodjine_stranice(admin_klijent, ime):
    assert admin_klijent.get(reverse(ime)).status_code == 403


# --- Historija -------------------------------------------------------------


def test_historija_vodje(client, admin, vodja, kolaci, prevoz):
    stara = posjeta(admin, gost="Stara", sekcije=[kolaci])
    zavrsi(stara)
    otkazana = posjeta(admin, gost="Otkazana", sekcije=[kolaci])
    Posjeta.objects.filter(pk=otkazana.pk).update(status=Posjeta.Status.OTKAZANA)
    posjeta(admin, gost="Buduća", sekcije=[kolaci])
    tudja = posjeta(admin, gost="Tuđa", sekcije=[prevoz])
    zavrsi(tudja)

    client.force_login(vodja)
    imena = [p.naziv_gostiju for p in client.get(reverse("posjete:historija")).context["stranica"]]
    assert sorted(imena) == ["Otkazana", "Stara"]


def test_historija_ostaje_i_kad_sekcija_promijeni_vodju(client, admin, vodja, kolaci):
    zavrsi(posjeta(admin, gost="Stara", sekcije=[kolaci]))
    novi = Korisnik.objects.create_user(email="n@ikre.ba", ime_i_prezime="Novi")
    korisnici_servisi.dodijeli_vodju(kolaci, novi)
    client.force_login(vodja)
    assert len(client.get(reverse("posjete:historija")).context["stranica"]) == 1


# --- Upiti (admin) ---------------------------------------------------------


@pytest.fixture
def vise_posjeta(admin, kolaci, prevoz):
    drugi_admin = Korisnik.objects.create_superuser(
        email="a2@ikre.ba", password="x", ime_i_prezime="Drugi Admin"
    )
    posjeta(admin, gost="Amra Hadžić", za=timedelta(days=2), sekcije=[kolaci])
    posjeta(drugi_admin, gost="Edin Begić", za=timedelta(days=10), sekcije=[prevoz],
            razlog="Potpisivanje ugovora")
    zavrsi(posjeta(admin, gost="Stari Gost", sekcije=[kolaci]))
    o = posjeta(admin, gost="Otkazani Gost", sekcije=[kolaci])
    Posjeta.objects.filter(pk=o.pk).update(status=Posjeta.Status.OTKAZANA)


def imena(klijent, **parametri):
    o = klijent.get(reverse("posjete:upiti"), parametri)
    assert o.status_code == 200
    return [p.naziv_gostiju for p in o.context["stranica"]]


def test_upiti_zadano_nadolazece_po_datumu(admin_klijent, vise_posjeta):
    assert imena(admin_klijent) == ["Amra Hadžić", "Edin Begić"]


def test_upiti_stanja(admin_klijent, vise_posjeta):
    assert imena(admin_klijent, stanje="zavrsene") == ["Stari Gost"]
    assert imena(admin_klijent, stanje="otkazane") == ["Otkazani Gost"]
    assert len(imena(admin_klijent, stanje="sve")) == 4


def test_upiti_pretraga(admin_klijent, vise_posjeta):
    assert imena(admin_klijent, q="hadžić") == ["Amra Hadžić"]
    assert imena(admin_klijent, q="ugovor") == ["Edin Begić"]  # razlog
    assert len(imena(admin_klijent, q="Općina", stanje="sve")) == 4  # institucija, bez duplikata


def test_upiti_samo_moje(admin_klijent, vise_posjeta):
    assert imena(admin_klijent, samo_moje="on") == ["Amra Hadžić"]


def test_upiti_po_datumu(admin_klijent, vise_posjeta):
    dan = timezone.localdate() + timedelta(days=10)
    assert imena(admin_klijent, od=dan.isoformat(), do=dan.isoformat()) == ["Edin Begić"]
    o = admin_klijent.get(reverse("posjete:upiti"), {"od": dan.isoformat(), "do": "2020-01-01"})
    assert "prije datuma" in o.content.decode()


def test_upiti_po_statusu_sekcije(admin_klijent, admin, vodja, kolaci, vise_posjeta):
    z = Zadatak.objects.get(posjeta__gosti__ime_i_prezime="Amra Hadžić")
    servisi.odgovori(z, vodja, "NIJE_OBAVLJENO", "x")
    assert imena(admin_klijent, status="nije_obavljeno") == ["Amra Hadžić"]
    assert imena(admin_klijent, status="na_cekanju") == ["Edin Begić"]


def test_upiti_htmx_vraca_samo_rezultate(admin_klijent, vise_posjeta):
    o = admin_klijent.get(reverse("posjete:upiti"), {"q": "Amra"}, HTTP_HX_REQUEST="true")
    html = o.content.decode()
    assert o.context["stranica"].paginator.count == 1
    assert "Pronađeno" in html and "<html" not in html
    assert "Očisti filtere (1)" in html


def test_upiti_paginacija(admin_klijent, admin, kolaci):
    for i in range(23):
        posjeta(admin, gost=f"Gost {i:02}", za=timedelta(days=1, hours=i), sekcije=[kolaci])
    assert len(imena(admin_klijent)) == 20
    assert len(imena(admin_klijent, stranica=2)) == 3


# --- Kalendar --------------------------------------------------------------


def test_kalendar_posjeta_na_vise_dana(admin):
    dolazak = timezone.localtime().replace(hour=10, minute=0) + timedelta(days=40)
    p = servisi.kreiraj_posjetu(
        admin,
        {"razlog": "x", "lokacija": "", "napomena": "",
         "datum_dolaska": dolazak, "datum_odlaska": dolazak + timedelta(days=2)},
        [{"ime_i_prezime": "Višednevni"}],
        [],
    )
    d = dolazak.date()
    sedmice = upiti.kalendar_mjeseca(d.year, d.month, Posjeta.objects.all())
    dani = {x["datum"]: x["posjete"] for s in sedmice for x in s}
    for i in range(3):
        if d + timedelta(days=i) in dani:
            assert dani[d + timedelta(days=i)] == [p]
    assert dani.get(d - timedelta(days=1), []) == []
    assert all(len(s) == 7 for s in sedmice) and sedmice[0][0].get("datum").weekday() == 0


def test_kalendar_view(client, admin, vodja, kolaci, prevoz):
    p = posjeta(admin, gost="Kolači gost", sekcije=[kolaci])
    posjeta(admin, gost="Prevoz gost", sekcije=[prevoz])
    dan = timezone.localdate(p.datum_dolaska)
    client.force_login(vodja)
    o = client.get(reverse("posjete:kalendar"), {"mjesec": dan.strftime("%Y-%m"), "dan": dan.isoformat()})
    html = o.content.decode()
    assert "Kolači gost" in html and "Prevoz gost" not in html  # vođa vidi samo svoje
    assert client.get(reverse("posjete:kalendar"), {"mjesec": "smeće"}).status_code == 200


def test_sve_stranice_se_otvaraju(client, admin, vodja, kolaci):
    p = posjeta(admin, sekcije=[kolaci])
    client.force_login(admin)
    for url in [reverse("pocetna"), reverse("posjete:upiti"), p.get_absolute_url()]:
        assert client.get(url).status_code == 200
    client.force_login(vodja)
    for url in [reverse("pocetna"), reverse("posjete:moje_obaveze"), reverse("posjete:historija")]:
        assert client.get(url).status_code == 200
