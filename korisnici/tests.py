import re
from datetime import timedelta

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from korisnici import servisi
from korisnici.models import Korisnik, Sekcija
from posjete.models import HistorijaZadatka, Posjeta, Zadatak

pytestmark = pytest.mark.django_db


def link_iz_emaila(poruka):
    return re.search(r"http://testserver(/lozinka/\S+/)", poruka.body).group(1)


# --- Prijava ---------------------------------------------------------------


def test_prijava_emailom_bez_obzira_na_velika_slova(client, vodja):
    odgovor = client.post(
        reverse("korisnici:prijava"),
        {"username": "VODJA@ikre.ba", "password": "Tajna-lozinka-1"},
    )
    assert odgovor.status_code == 302
    assert client.get(reverse("pocetna")).status_code == 200


def test_pogresna_lozinka(client, vodja):
    odgovor = client.post(
        reverse("korisnici:prijava"), {"username": vodja.email, "password": "pogresno"}
    )
    assert odgovor.status_code == 200
    assert "Pogrešan email ili lozinka" in odgovor.content.decode()


def test_neprijavljen_ide_na_prijavu(client):
    odgovor = client.get(reverse("pocetna"))
    assert odgovor.status_code == 302
    assert odgovor.url.startswith(reverse("korisnici:prijava"))


def test_deaktiviran_se_ne_moze_prijaviti(client, vodja):
    servisi.deaktiviraj_vodju(vodja)
    odgovor = client.post(
        reverse("korisnici:prijava"), {"username": vodja.email, "password": "Tajna-lozinka-1"}
    )
    assert odgovor.status_code == 200
    assert "_auth_user_id" not in client.session


def test_odjava(vodja_klijent):
    vodja_klijent.post(reverse("korisnici:odjava"))
    assert vodja_klijent.get(reverse("pocetna")).status_code == 302


# --- Uloge -----------------------------------------------------------------


@pytest.mark.parametrize(
    "ime", ["korisnici:vodje", "korisnici:vodja_novi", "korisnici:sekcije", "korisnici:sekcija_nova"]
)
def test_vodja_nema_pristup_administraciji(vodja_klijent, ime):
    assert vodja_klijent.get(reverse(ime)).status_code == 403


def test_admin_ima_pristup_administraciji(admin_klijent):
    assert admin_klijent.get(reverse("korisnici:vodje")).status_code == 200
    assert admin_klijent.get(reverse("korisnici:sekcije")).status_code == 200


def test_pocetne_sekcije_postoje():
    assert set(Sekcija.objects.values_list("naziv", flat=True)) >= {
        "Čišćenje", "Kolači", "Dekoracije", "Hotel", "Prevoz"
    }


# --- Dodavanje vođe i pozivnica ---------------------------------------------


def test_admin_dodaje_vodju_i_vodja_postavlja_lozinku(
    admin_klijent, client, django_capture_on_commit_callbacks
):
    kolaci = Sekcija.objects.get(naziv="Kolači")
    hotel = Sekcija.objects.get(naziv="Hotel")
    with django_capture_on_commit_callbacks(execute=True):
        odgovor = admin_klijent.post(
            reverse("korisnici:vodja_novi"),
            {
                "ime_i_prezime": "Lejla Lider",
                "email": "Lejla@Ikre.ba",
                "telefon": "061 123 456",
                "sekcije": [kolaci.pk, hotel.pk],
            },
        )
    assert odgovor.status_code == 302

    vodja = Korisnik.objects.get(email="lejla@ikre.ba")
    assert vodja.je_vodja and not vodja.ima_lozinku
    assert set(vodja.sekcije.all()) == {kolaci, hotel}

    assert len(mail.outbox) == 1
    poruka = mail.outbox[0]
    assert poruka.to == ["lejla@ikre.ba"]
    assert "Hotel, Kolači" in poruka.body

    # Vođa otvara link: Django preusmjeri na URL sa "set-password" tokenom.
    admin_klijent.logout()
    odgovor = client.get(link_iz_emaila(poruka), follow=True)
    assert odgovor.context["validlink"]
    odgovor = client.post(
        odgovor.redirect_chain[-1][0],
        {"new_password1": "Moja-nova-lozinka-7", "new_password2": "Moja-nova-lozinka-7"},
    )
    assert odgovor.status_code == 302
    vodja.refresh_from_db()
    assert vodja.check_password("Moja-nova-lozinka-7")
    assert client.get(reverse("pocetna")).status_code == 200  # odmah prijavljen


def test_email_mora_biti_jedinstven(admin_klijent, vodja):
    odgovor = admin_klijent.post(
        reverse("korisnici:vodja_novi"),
        {"ime_i_prezime": "Duplikat", "email": "VODJA@ikre.ba"},
    )
    assert odgovor.status_code == 200
    assert "već postoji" in odgovor.content.decode()


def test_sekcija_prelazi_na_novog_vodju(admin_klijent, vodja):
    prevoz = Sekcija.objects.get(naziv="Prevoz")
    servisi.dodijeli_vodju(prevoz, vodja)
    admin_klijent.post(
        reverse("korisnici:vodja_novi"),
        {"ime_i_prezime": "Novi", "email": "novi@ikre.ba", "sekcije": [prevoz.pk]},
    )
    prevoz.refresh_from_db()
    assert prevoz.vodja.email == "novi@ikre.ba"


def test_izmjena_vodje_oduzima_neoznacene_sekcije(admin_klijent, vodja):
    kolaci = Sekcija.objects.get(naziv="Kolači")
    hotel = Sekcija.objects.get(naziv="Hotel")
    servisi.postavi_sekcije_vodje(vodja, [kolaci, hotel])
    admin_klijent.post(
        reverse("korisnici:vodja_izmjena", args=[vodja.pk]),
        {"ime_i_prezime": vodja.ime_i_prezime, "email": vodja.email, "sekcije": [hotel.pk]},
    )
    kolaci.refresh_from_db()
    assert kolaci.vodja is None
    assert list(vodja.sekcije.all()) == [hotel]


def test_ponovna_pozivnica(admin_klijent):
    pozvani = Korisnik.objects.create_user(email="p@ikre.ba", ime_i_prezime="Pozvani")
    admin_klijent.post(reverse("korisnici:vodja_pozivnica", args=[pozvani.pk]))
    assert len(mail.outbox) == 1


# --- Zaboravljena lozinka --------------------------------------------------


def test_zaboravljena_lozinka_salje_link(client, vodja):
    client.post(reverse("korisnici:zaboravljena_lozinka"), {"email": "Vodja@ikre.ba"})
    assert len(mail.outbox) == 1
    assert "/lozinka/" in mail.outbox[0].body


def test_zaboravljena_lozinka_radi_i_za_pozvanog_bez_lozinke(client):
    Korisnik.objects.create_user(email="pozvani@ikre.ba", ime_i_prezime="Pozvani")
    client.post(reverse("korisnici:zaboravljena_lozinka"), {"email": "pozvani@ikre.ba"})
    assert len(mail.outbox) == 1


def test_zaboravljena_lozinka_ne_otkriva_nepostojeci_email(client):
    odgovor = client.post(reverse("korisnici:zaboravljena_lozinka"), {"email": "nema@ikre.ba"})
    assert odgovor.status_code == 302
    assert len(mail.outbox) == 0


# --- Deaktivacija i promjena vođe ------------------------------------------


def napravi_zadatak(sekcija, vodja, kreirao, odlazak_za=timedelta(days=2)):
    sada = timezone.now()
    posjeta = Posjeta.objects.create(
        kreirao=kreirao,
        razlog="Sastanak",
        datum_dolaska=sada + odlazak_za - timedelta(hours=3),
        datum_odlaska=sada + odlazak_za,
    )
    return Zadatak.objects.create(
        posjeta=posjeta,
        sekcija=sekcija,
        vodja=vodja,
        rok_od=sada,
        rok_do=sada + timedelta(days=1),
    )


def test_deaktivacija_ostavlja_sekcije_bez_vodje(admin_klijent, vodja):
    kolaci = Sekcija.objects.get(naziv="Kolači")
    servisi.dodijeli_vodju(kolaci, vodja)
    admin_klijent.post(reverse("korisnici:vodja_deaktivacija", args=[vodja.pk]))
    vodja.refresh_from_db()
    kolaci.refresh_from_db()
    assert not vodja.is_active
    assert kolaci.vodja is None


def test_novi_vodja_preuzima_samo_otvorene_zadatke(admin, vodja):
    kolaci = Sekcija.objects.get(naziv="Kolači")
    servisi.dodijeli_vodju(kolaci, vodja)
    otvoren = napravi_zadatak(kolaci, vodja, admin)
    zavrsen = napravi_zadatak(kolaci, vodja, admin, odlazak_za=timedelta(days=-1))
    novi = Korisnik.objects.create_user(email="novi@ikre.ba", ime_i_prezime="Novi Vođa")

    prebaceni = servisi.dodijeli_vodju(kolaci, novi, admin)

    assert prebaceni == [otvoren]
    otvoren.refresh_from_db()
    zavrsen.refresh_from_db()
    assert otvoren.vodja == novi
    assert zavrsen.vodja == vodja  # historija ostaje tačna
    zapis = otvoren.historija.get()
    assert zapis.akcija == HistorijaZadatka.Akcija.VODJA_PROMIJENJEN
    assert zapis.korisnik == admin


def test_promjena_vodje_kroz_formu_sekcije(admin_klijent, admin, vodja):
    hotel = Sekcija.objects.get(naziv="Hotel")
    zadatak = napravi_zadatak(hotel, None, admin)
    odgovor = admin_klijent.post(
        reverse("korisnici:sekcija_izmjena", args=[hotel.pk]),
        {"naziv": "Hotel", "vodja": vodja.pk, "aktivna": "on"},
    )
    assert odgovor.status_code == 302
    hotel.refresh_from_db()
    zadatak.refresh_from_db()
    assert hotel.vodja == vodja
    assert zadatak.vodja == vodja


def test_nova_sekcija_i_jedinstven_naziv(admin_klijent):
    admin_klijent.post(reverse("korisnici:sekcija_nova"), {"naziv": "  Ozvučenje ", "aktivna": "on"})
    assert Sekcija.objects.filter(naziv="Ozvučenje").exists()
    odgovor = admin_klijent.post(reverse("korisnici:sekcija_nova"), {"naziv": "ozvučenje"})
    assert "već postoji" in odgovor.content.decode()


def test_neuspio_email_ne_rusi_stranicu(admin_klijent, monkeypatch, django_capture_on_commit_callbacks):
    def pukne(self, *a, **k):
        raise UnicodeEncodeError("charmap", "đ", 0, 1, "test")

    monkeypatch.setattr("django.core.mail.EmailMultiAlternatives.send", pukne)
    with django_capture_on_commit_callbacks(execute=True):
        odgovor = admin_klijent.post(
            reverse("korisnici:vodja_novi"),
            {"ime_i_prezime": "Đorđe Đurić", "email": "dj@ikre.ba"},
        )
    assert odgovor.status_code == 302
    assert Korisnik.objects.filter(email="dj@ikre.ba").exists()
