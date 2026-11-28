"""Faza 6: obavijesti u aplikaciji, emailovi, podsjetnici i kašnjenja."""

from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from korisnici import servisi as korisnici_servisi
from korisnici.models import Korisnik, Sekcija
from notifikacije.models import Notifikacija
from notifikacije.zadaci import provjeri_rokove
from posjete import servisi
from posjete.models import Zadatak

pytestmark = pytest.mark.django_db
Tip = Notifikacija.Tip


@pytest.fixture
def kolaci(vodja):
    s = Sekcija.objects.get(naziv="Kolači")
    korisnici_servisi.dodijeli_vodju(s, vodja)
    s.refresh_from_db()
    return s


@pytest.fixture
def prevoz():
    return Sekcija.objects.get(naziv="Prevoz")


def napravi(admin, sekcije, rok_od_za=timedelta(days=3), rok_do_za=timedelta(days=4),
            dolazak_za=timedelta(days=5)):
    dolazak = timezone.now() + dolazak_za
    return servisi.kreiraj_posjetu(
        admin,
        {"razlog": "Sastanak", "lokacija": "Sala", "napomena": "",
         "datum_dolaska": dolazak, "datum_odlaska": dolazak + timedelta(hours=3)},
        [{"ime_i_prezime": "Amra Gost"}],
        [(s, {"rok_od": timezone.now() + rok_od_za, "rok_do": timezone.now() + rok_do_za,
              "napomena": "Dvije torte"}) for s in sekcije],
    )


def obavijesti(korisnik, tip=None):
    qs = Notifikacija.objects.filter(korisnik=korisnik)
    return qs.filter(tip=tip) if tip else qs


# --- Događaji --------------------------------------------------------------


def test_nova_posjeta_obavjestava_vodju(admin, vodja, kolaci, prevoz,
                                        django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        p = napravi(admin, [kolaci, prevoz])
    z = p.zadaci.get(sekcija=kolaci)
    [n] = obavijesti(vodja)
    assert n.tip == Tip.NOVA_POSJETA and n.zadatak == z and not n.procitano
    assert "Kolači" in n.naslov and "Amra Gost" in n.naslov
    assert "Dvije torte" in n.tekst
    # jedan email, s direktnim linkom na zadatak; Prevoz nema vođu pa nema ni emaila
    [email] = mail.outbox
    assert email.to == [vodja.email]
    assert f"http://testserver{z.get_absolute_url()}" in email.body
    assert email.subject.startswith("IKRE: Novi zadatak")
    assert not obavijesti(admin).exists()


def test_odgovor_obavjestava_sve_admine(admin, vodja, kolaci):
    drugi = Korisnik.objects.create_superuser(email="a2@ikre.ba", password="x", ime_i_prezime="Drugi")
    neaktivni = Korisnik.objects.create_superuser(email="a3@ikre.ba", password="x", ime_i_prezime="Bivši")
    neaktivni.is_active = False
    neaktivni.save()
    z = napravi(admin, [kolaci]).zadaci.get()

    servisi.odgovori(z, vodja, "NIJE_OBAVLJENO", "Nema brašna")
    for a in (admin, drugi):
        [n] = obavijesti(a, Tip.ODGOVOR)
        assert "Nije obavljeno" in n.naslov and "Nema brašna" in n.tekst
    assert not obavijesti(neaktivni).exists()

    servisi.odgovori(z, vodja, "OBAVLJENO", "Kupljeno")
    assert obavijesti(admin, Tip.PROMJENA_ODGOVORA).count() == 1


def test_izmjena_posjete_i_roka(admin, vodja, kolaci):
    p = napravi(admin, [kolaci])
    z = p.zadaci.get()
    podaci = {f: getattr(p, f) for f in servisi.POLJA_POSJETE}
    rok = {"rok_od": z.rok_od, "rok_do": z.rok_do, "napomena": z.napomena_za_sekciju}

    servisi.izmijeni_posjetu(p, admin, {**podaci, "razlog": "Novo"}, [{"ime_i_prezime": "Amra Gost"}],
                             [(kolaci, rok)])
    [n] = obavijesti(vodja, Tip.IZMJENA_POSJETE)
    assert "razlog" in n.tekst and "odgovorite ponovo" in n.tekst

    podaci["razlog"] = "Novo"
    novi_rok = {**rok, "rok_do": z.rok_do + timedelta(hours=1)}
    servisi.izmijeni_posjetu(p, admin, podaci, [{"ime_i_prezime": "Amra Gost"}], [(kolaci, novi_rok)])
    assert obavijesti(vodja, Tip.IZMJENA_ROKA).count() == 1


def test_bez_izmjena_nema_obavijesti(admin, vodja, kolaci):
    p = napravi(admin, [kolaci])
    z = p.zadaci.get()
    podaci = {f: getattr(p, f) for f in servisi.POLJA_POSJETE}
    rok = {"rok_od": z.rok_od, "rok_do": z.rok_do, "napomena": z.napomena_za_sekciju}
    servisi.izmijeni_posjetu(p, admin, podaci, [{"ime_i_prezime": "Amra Gost"}], [(kolaci, rok)])
    assert obavijesti(vodja).count() == 1  # samo prvobitna "nova posjeta"


def test_dodana_i_uklonjena_sekcija(admin, vodja, kolaci):
    hotel = Sekcija.objects.get(naziv="Hotel")
    korisnici_servisi.dodijeli_vodju(hotel, vodja)
    hotel.refresh_from_db()
    p = napravi(admin, [kolaci])
    z = p.zadaci.get()
    podaci = {f: getattr(p, f) for f in servisi.POLJA_POSJETE}
    rok = {"rok_od": z.rok_od, "rok_do": z.rok_do, "napomena": z.napomena_za_sekciju}
    gosti = [{"ime_i_prezime": "Amra Gost"}]

    servisi.izmijeni_posjetu(p, admin, podaci, gosti, [(kolaci, rok), (hotel, rok)])
    assert obavijesti(vodja, Tip.NOVA_SEKCIJA).get().zadatak.sekcija == hotel
    servisi.izmijeni_posjetu(p, admin, podaci, gosti, [(hotel, rok)])
    assert obavijesti(vodja, Tip.SEKCIJA_UKLONJENA).get().zadatak.sekcija == kolaci


def test_otkazivanje_obavjestava_vodje(admin, vodja, kolaci, prevoz):
    p = napravi(admin, [kolaci, prevoz])
    servisi.otkazi_posjetu(p, admin, "Gosti odgodili")
    [n] = obavijesti(vodja, Tip.POSJETA_OTKAZANA)
    assert "Gosti odgodili" in n.tekst


def test_novi_vodja_dobija_preuzete_zadatke(admin, prevoz):
    napravi(admin, [prevoz])  # bez vođe - niko ne dobija obavijest
    assert not Notifikacija.objects.exists()
    novi = Korisnik.objects.create_user(email="p@ikre.ba", ime_i_prezime="Prevoznik")
    korisnici_servisi.dodijeli_vodju(prevoz, novi)
    [n] = obavijesti(novi)
    assert n.tip == Tip.NOVA_SEKCIJA and "Preuzeli ste" in n.naslov


def test_email_tek_nakon_uspjesne_transakcije(admin, vodja, kolaci,
                                              django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        napravi(admin, [kolaci])
    assert mail.outbox == [] and len(callbacks) == 1


# --- Podsjetnici i kašnjenja -----------------------------------------------


def test_podsjetnik_24h_prije_roka(admin, vodja, kolaci):
    z = napravi(admin, [kolaci], rok_od_za=timedelta(days=2)).zadaci.get()
    assert provjeri_rokove()["podsjetnici"] == 0  # još rano

    Zadatak.objects.filter(pk=z.pk).update(rok_od=timezone.now() + timedelta(hours=23))
    assert provjeri_rokove()["podsjetnici"] == 1
    assert provjeri_rokove()["podsjetnici"] == 0  # ne šalje se dvaput
    [n] = obavijesti(vodja, Tip.PODSJETNIK)
    assert n.zadatak_id == z.pk


def test_nema_podsjetnika_ako_je_odgovoreno(admin, vodja, kolaci):
    z = napravi(admin, [kolaci], rok_od_za=timedelta(days=2)).zadaci.get()
    servisi.odgovori(z, vodja, "U_PROCESU")
    Zadatak.objects.filter(pk=z.pk).update(rok_od=timezone.now() + timedelta(hours=2))
    assert provjeri_rokove()["podsjetnici"] == 0


def test_kratak_rok_nema_odvojen_podsjetnik(admin, vodja, kolaci):
    """Rok počinje za manje od 24h: obavijest o novom zadatku je ujedno podsjetnik."""
    z = napravi(admin, [kolaci], rok_od_za=timedelta(hours=5)).zadaci.get()
    assert z.podsjetnik_poslan
    assert provjeri_rokove()["podsjetnici"] == 0


def test_kasnjenje_vodji_i_adminima(admin, vodja, kolaci):
    z = napravi(admin, [kolaci], rok_od_za=timedelta(days=-2), rok_do_za=timedelta(days=-1),
                dolazak_za=timedelta(days=1)).zadaci.get()
    assert provjeri_rokove()["kasnjenja"] == 1
    assert provjeri_rokove()["kasnjenja"] == 0
    assert obavijesti(vodja, Tip.KASNJENJE).get().zadatak_id == z.pk
    assert obavijesti(admin, Tip.KASNJENJE).count() == 1


def test_u_procesu_takodje_kasni_ali_obavljeno_ne(admin, vodja, kolaci):
    p = napravi(admin, [kolaci], rok_od_za=timedelta(days=-2), rok_do_za=timedelta(days=-1),
                dolazak_za=timedelta(days=1))
    z = p.zadaci.get()
    servisi.odgovori(z, vodja, "OBAVLJENO")
    assert provjeri_rokove()["kasnjenja"] == 0
    servisi.odgovori(z, vodja, "U_PROCESU")
    assert provjeri_rokove()["kasnjenja"] == 1


def test_otkazana_posjeta_ne_salje_podsjetnike(admin, vodja, kolaci):
    p = napravi(admin, [kolaci], rok_od_za=timedelta(hours=30))
    servisi.otkazi_posjetu(p, admin)
    Zadatak.objects.filter(posjeta=p).update(rok_od=timezone.now() + timedelta(hours=1))
    assert provjeri_rokove() == {"podsjetnici": 0, "kasnjenja": 0}


def test_promjena_roka_ponovo_omogucava_podsjetnik(admin, vodja, kolaci):
    p = napravi(admin, [kolaci], rok_od_za=timedelta(days=2))
    z = p.zadaci.get()
    Zadatak.objects.filter(pk=z.pk).update(podsjetnik_poslan=True)
    podaci = {f: getattr(p, f) for f in servisi.POLJA_POSJETE}
    rok = {"rok_od": z.rok_od + timedelta(hours=1), "rok_do": z.rok_do, "napomena": z.napomena_za_sekciju}
    servisi.izmijeni_posjetu(p, admin, podaci, [{"ime_i_prezime": "Amra Gost"}], [(kolaci, rok)])
    z.refresh_from_db()
    assert not z.podsjetnik_poslan


def test_komanda_provjeri_rokove(capsys):
    call_command("provjeri_rokove")
    assert "Podsjetnika: 0" in capsys.readouterr().out


def test_raspored_postoji():
    from django_q.models import Schedule

    s = Schedule.objects.get(func="notifikacije.zadaci.provjeri_rokove")
    assert s.schedule_type == Schedule.MINUTES and s.minutes == 15


# --- Zvonce i stranica obavijesti ------------------------------------------


def test_zvonce_i_citanje(client, admin, vodja, kolaci):
    napravi(admin, [kolaci])
    napravi(admin, [kolaci])
    client.force_login(vodja)
    o = client.get(reverse("pocetna"))
    assert o.context["broj_neprocitanih"] == 2

    n = obavijesti(vodja).first()
    o = client.get(reverse("notifikacije:otvori", args=[n.pk]))
    assert o.status_code == 302 and o.url == n.zadatak.get_absolute_url()
    n.refresh_from_db()
    assert n.procitano and n.procitano_u

    client.post(reverse("notifikacije:procitaj_sve"))
    assert not obavijesti(vodja).filter(procitano=False).exists()
    assert client.get(reverse("notifikacije:lista")).status_code == 200


def test_otvaranje_zadatka_cita_njegove_obavijesti(client, admin, vodja, kolaci):
    z = napravi(admin, [kolaci]).zadaci.get()
    client.force_login(vodja)
    client.get(z.get_absolute_url())
    assert not obavijesti(vodja).filter(procitano=False).exists()


def test_tudja_obavijest_se_ne_moze_otvoriti(client, admin, vodja, kolaci):
    napravi(admin, [kolaci])
    n = obavijesti(vodja).get()
    client.force_login(admin)
    assert client.get(reverse("notifikacije:otvori", args=[n.pk])).status_code == 404
