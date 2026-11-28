from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Posjeta(models.Model):
    """
    Najava posjete koju unosi admin. Za svaku oznacenu sekciju nastaje jedan
    `Zadatak`, a vodja te sekcije vidi samo svoj zadatak.

    "Zavrsena" posjeta se ne cuva kao status - izvodi se iz `datum_odlaska`.
    """

    class Status(models.TextChoices):
        AKTIVNA = "AKTIVNA", "Aktivna"
        OTKAZANA = "OTKAZANA", "Otkazana"

    kreirao = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="kreirao",
        on_delete=models.PROTECT,
        related_name="kreirane_posjete",
    )
    razlog = models.TextField("razlog posjete")
    lokacija = models.CharField(
        "lokacija / prostorija",
        max_length=200,
        blank=True,
        help_text="Npr. „Velika sala, prvi sprat“.",
    )
    napomena = models.TextField("napomena", blank=True)

    datum_dolaska = models.DateTimeField("dolazak")
    datum_odlaska = models.DateTimeField("odlazak")

    status = models.CharField(
        "status", max_length=10, choices=Status.choices, default=Status.AKTIVNA
    )
    otkazana_u = models.DateTimeField("otkazana u", null=True, blank=True)
    otkazao = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="otkazao",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="otkazane_posjete",
    )

    kreirano = models.DateTimeField("kreirano", default=timezone.now)
    izmijenjeno = models.DateTimeField("izmijenjeno", auto_now=True)

    class Meta:
        verbose_name = "posjeta"
        verbose_name_plural = "posjete"
        ordering = ["-datum_dolaska"]
        indexes = [
            models.Index(fields=["datum_dolaska"]),
            models.Index(fields=["status", "datum_odlaska"]),
        ]

    def __str__(self):
        return f"{self.naziv_gostiju} – {self.datum_dolaska:%d.%m.%Y. %H:%M}"

    def get_absolute_url(self):
        return reverse("posjete:detalji", args=[self.pk])

    @property
    def naziv_gostiju(self):
        """Kratak opis gostiju za liste i naslove emailova."""
        imena = [g.ime_i_prezime for g in self.gosti.all()]
        if not imena:
            return "Posjeta bez gostiju"
        if len(imena) == 1:
            return imena[0]
        return f"{imena[0]} i još {len(imena) - 1}"

    @property
    def je_otkazana(self):
        return self.status == self.Status.OTKAZANA

    @property
    def je_zavrsena(self):
        """Posjeta je zavrsena kad prode vrijeme odlaska. Tada se odgovori zaključavaju."""
        return timezone.now() > self.datum_odlaska

    @property
    def prihvata_odgovore(self):
        return not self.je_otkazana and not self.je_zavrsena


class Gost(models.Model):
    """Jedna osoba na posjeti. Posjeta moze imati vise gostiju."""

    posjeta = models.ForeignKey(
        Posjeta, verbose_name="posjeta", on_delete=models.CASCADE, related_name="gosti"
    )
    ime_i_prezime = models.CharField("ime i prezime", max_length=150)
    institucija = models.CharField("institucija", max_length=200, blank=True)
    funkcija = models.CharField("funkcija", max_length=200, blank=True)

    class Meta:
        verbose_name = "gost"
        verbose_name_plural = "gosti"
        ordering = ["pk"]

    def __str__(self):
        return self.ime_i_prezime


class Zadatak(models.Model):
    """
    Obaveza jedne sekcije na jednoj posjeti.

    `vodja` se upisuje u trenutku kreiranja i ostaje zapamcen i kad admin
    kasnije dodijeli sekciju nekom drugom - tako historija ostaje tacna.

    "Kasni" se ne cuva u bazi; racuna se iz `status` i `rok_do`.
    """

    class Status(models.TextChoices):
        NA_CEKANJU = "NA_CEKANJU", "Na čekanju"
        U_PROCESU = "U_PROCESU", "U procesu"
        OBAVLJENO = "OBAVLJENO", "Obavljeno"
        NIJE_OBAVLJENO = "NIJE_OBAVLJENO", "Nije obavljeno"
        OTKAZANO = "OTKAZANO", "Otkazano"

    posjeta = models.ForeignKey(
        Posjeta, verbose_name="posjeta", on_delete=models.CASCADE, related_name="zadaci"
    )
    sekcija = models.ForeignKey(
        "korisnici.Sekcija",
        verbose_name="sekcija",
        on_delete=models.PROTECT,
        related_name="zadaci",
    )
    vodja = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="vođa",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="zadaci",
    )

    rok_od = models.DateTimeField("rok od")
    rok_do = models.DateTimeField("rok do")
    napomena_za_sekciju = models.TextField("napomena za sekciju", blank=True)

    status = models.CharField(
        "status", max_length=15, choices=Status.choices, default=Status.NA_CEKANJU
    )
    komentar = models.TextField("komentar vođe", blank=True)
    odgovorio = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="odgovorio",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="odgovoreni_zadaci",
    )
    odgovoreno_u = models.DateTimeField("odgovoreno u", null=True, blank=True)

    izmijenjeno_oznaka = models.BooleanField(
        "izmijenjeno",
        default=False,
        help_text="Postavlja se kad izmjena posjete vrati zadatak na čekanje.",
    )

    # Da periodicni posao ne salje isti email dva puta.
    podsjetnik_poslan = models.BooleanField("podsjetnik poslan", default=False)
    kasnjenje_poslano = models.BooleanField("obavijest o kašnjenju poslana", default=False)

    kreirano = models.DateTimeField("kreirano", default=timezone.now)
    izmijenjeno = models.DateTimeField("izmijenjeno", auto_now=True)

    class Meta:
        verbose_name = "zadatak"
        verbose_name_plural = "zadaci"
        ordering = ["rok_do", "sekcija__naziv"]
        constraints = [
            models.UniqueConstraint(
                fields=["posjeta", "sekcija"], name="jedan_zadatak_po_sekciji_na_posjeti"
            ),
            models.CheckConstraint(
                condition=models.Q(rok_do__gte=models.F("rok_od")),
                name="rok_do_nije_prije_rok_od",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "rok_do"]),
            models.Index(fields=["vodja", "status"]),
        ]

    def __str__(self):
        return f"{self.sekcija} – {self.get_status_display()}"

    def get_absolute_url(self):
        return reverse("posjete:zadatak", args=[self.pk])

    # Statusi koje vođa može izabrati kao odgovor.
    ODGOVORI = (Status.OBAVLJENO, Status.U_PROCESU, Status.NIJE_OBAVLJENO)
    # Zadatak nije završen: ako prođe rok, kasni.
    OTVORENI = (Status.NA_CEKANJU, Status.U_PROCESU)

    @property
    def kasni(self):
        """Rok je prošao, a zadatak nije ni obavljen ni odbijen."""
        return self.status in self.OTVORENI and timezone.now() > self.rok_do

    @property
    def ceka_odgovor(self):
        return self.status == self.Status.NA_CEKANJU

    @property
    def je_odgovoren(self):
        """Vođa je odgovorio (makar i "U procesu")."""
        return self.status in self.ODGOVORI

    @property
    def moze_odgovoriti(self):
        """Odgovor i promjena odgovora su moguci samo dok posjeta ne zavrsi."""
        return self.status != self.Status.OTKAZANO and self.posjeta.prihvata_odgovore


class HistorijaZadatka(models.Model):
    """
    Zapis svake promjene na zadatku. Nikad se ne brise ni ne mijenja.

    `korisnik` je `null` kad promjenu napravi sistem (npr. periodicni posao).
    """

    class Akcija(models.TextChoices):
        KREIRAN = "KREIRAN", "Zadatak kreiran"
        ODGOVOR = "ODGOVOR", "Vođa odgovorio"
        PROMJENA_ODGOVORA = "PROMJENA_ODGOVORA", "Vođa promijenio odgovor"
        IZMJENA_POSJETE = "IZMJENA_POSJETE", "Posjeta izmijenjena"
        IZMJENA_ROKA = "IZMJENA_ROKA", "Rok izmijenjen"
        SEKCIJA_UKLONJENA = "SEKCIJA_UKLONJENA", "Sekcija uklonjena s posjete"
        POSJETA_OTKAZANA = "POSJETA_OTKAZANA", "Posjeta otkazana"
        VODJA_PROMIJENJEN = "VODJA_PROMIJENJEN", "Vođa sekcije promijenjen"

    zadatak = models.ForeignKey(
        Zadatak, verbose_name="zadatak", on_delete=models.CASCADE, related_name="historija"
    )
    korisnik = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="korisnik",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historija_zadataka",
    )
    akcija = models.CharField("akcija", max_length=20, choices=Akcija.choices)
    stari_status = models.CharField(
        "stari status", max_length=15, choices=Zadatak.Status.choices, blank=True
    )
    novi_status = models.CharField(
        "novi status", max_length=15, choices=Zadatak.Status.choices, blank=True
    )
    komentar = models.TextField("komentar", blank=True)
    kreirano = models.DateTimeField("kreirano", default=timezone.now)

    class Meta:
        verbose_name = "zapis historije"
        verbose_name_plural = "historija zadataka"
        ordering = ["-kreirano", "-pk"]
        indexes = [models.Index(fields=["zadatak", "-kreirano"])]

    def __str__(self):
        return f"{self.get_akcija_display()} – {self.kreirano:%d.%m.%Y. %H:%M}"
