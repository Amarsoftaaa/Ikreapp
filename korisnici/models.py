from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class KorisnikManager(BaseUserManager):
    """Kreira korisnike preko email adrese - korisnickog imena nema."""

    use_in_migrations = True

    def _create_user(self, email, password, **polja):
        if not email:
            raise ValueError("Email adresa je obavezna.")
        email = self.normalize_email(email).lower()
        korisnik = self.model(email=email, **polja)
        if password:
            korisnik.set_password(password)
        else:
            # Vodja koji je tek pozvan nema lozinku dok ne otvori link iz emaila.
            korisnik.set_unusable_password()
        korisnik.save(using=self._db)
        return korisnik

    def create_user(self, email, password=None, **polja):
        polja.setdefault("uloga", Korisnik.Uloga.VODJA)
        polja.setdefault("is_staff", False)
        polja.setdefault("is_superuser", False)
        return self._create_user(email, password, **polja)

    def create_superuser(self, email, password=None, **polja):
        polja["uloga"] = Korisnik.Uloga.ADMIN
        polja["is_staff"] = True
        polja["is_superuser"] = True
        return self._create_user(email, password, **polja)


class Korisnik(AbstractBaseUser, PermissionsMixin):
    """
    Admin ili vodja sekcije. Clanovi sekcija nemaju racune.

    Nema javne registracije: admin unosi vodju, a vodja lozinku postavlja
    preko linka koji dobije emailom.
    """

    class Uloga(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        VODJA = "VODJA", "Vođa sekcije"

    email = models.EmailField("email adresa", unique=True)
    ime_i_prezime = models.CharField("ime i prezime", max_length=150)
    uloga = models.CharField("uloga", max_length=10, choices=Uloga.choices, default=Uloga.VODJA)
    telefon = models.CharField("telefon", max_length=30, blank=True)

    is_active = models.BooleanField(
        "aktivan",
        default=True,
        help_text="Deaktiviran korisnik se ne može prijaviti, ali ostaje u historiji.",
    )
    is_staff = models.BooleanField("pristup Django adminu", default=False)

    kreirano = models.DateTimeField("kreirano", default=timezone.now)
    izmijenjeno = models.DateTimeField("izmijenjeno", auto_now=True)

    objects = KorisnikManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["ime_i_prezime"]

    class Meta:
        verbose_name = "korisnik"
        verbose_name_plural = "korisnici"
        ordering = ["ime_i_prezime"]

    def __str__(self):
        return self.ime_i_prezime or self.email

    def get_full_name(self):
        return self.ime_i_prezime

    def get_short_name(self):
        return self.ime_i_prezime.split(" ")[0] if self.ime_i_prezime else self.email

    @property
    def je_admin(self):
        return self.uloga == self.Uloga.ADMIN

    @property
    def je_vodja(self):
        return self.uloga == self.Uloga.VODJA

    @property
    def ima_lozinku(self):
        """False dok pozvani vodja ne otvori link i ne postavi lozinku."""
        return self.has_usable_password()


class Sekcija(models.Model):
    """
    Sekcija koja moze biti ukljucena u posjetu (ciscenje, kolaci, prevoz...).

    Svaka sekcija ima najvise jednog vodju, a jedna osoba moze voditi vise
    sekcija. `vodja` je `null` samo dok admin ne dodijeli novog - npr. nakon
    deaktivacije prethodnog.
    """

    naziv = models.CharField("naziv", max_length=100, unique=True)
    vodja = models.ForeignKey(
        Korisnik,
        verbose_name="vođa",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sekcije",
    )
    opis = models.TextField("opis", blank=True)
    aktivna = models.BooleanField(
        "aktivna",
        default=True,
        help_text="Neaktivna sekcija se ne nudi pri kreiranju nove posjete.",
    )

    kreirano = models.DateTimeField("kreirano", default=timezone.now)
    izmijenjeno = models.DateTimeField("izmijenjeno", auto_now=True)

    class Meta:
        verbose_name = "sekcija"
        verbose_name_plural = "sekcije"
        ordering = ["naziv"]

    def __str__(self):
        return self.naziv

    @property
    def ima_vodju(self):
        return self.vodja_id is not None and self.vodja.is_active
