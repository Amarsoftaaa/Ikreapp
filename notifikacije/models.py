from django.conf import settings
from django.db import models
from django.utils import timezone


class Notifikacija(models.Model):
    """
    Obavijest u aplikaciji - ono sto se prikazuje pod zvoncetom.

    Email za isti dogadaj salje se odvojeno, u pozadinskom poslu. Notifikacija
    se cuva i kad email ne prode, da korisnik ipak vidi obavijest.
    """

    class Tip(models.TextChoices):
        NOVA_POSJETA = "NOVA_POSJETA", "Nova posjeta"
        NOVA_SEKCIJA = "NOVA_SEKCIJA", "Sekcija dodana na posjetu"
        IZMJENA_POSJETE = "IZMJENA_POSJETE", "Posjeta izmijenjena"
        IZMJENA_ROKA = "IZMJENA_ROKA", "Rok izmijenjen"
        SEKCIJA_UKLONJENA = "SEKCIJA_UKLONJENA", "Sekcija uklonjena s posjete"
        POSJETA_OTKAZANA = "POSJETA_OTKAZANA", "Posjeta otkazana"
        ODGOVOR = "ODGOVOR", "Vođa odgovorio"
        PROMJENA_ODGOVORA = "PROMJENA_ODGOVORA", "Vođa promijenio odgovor"
        PODSJETNIK = "PODSJETNIK", "Podsjetnik na rok"
        KASNJENJE = "KASNJENJE", "Rok je prošao bez odgovora"

    korisnik = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="primalac",
        on_delete=models.CASCADE,
        related_name="notifikacije",
    )
    tip = models.CharField("tip", max_length=20, choices=Tip.choices)
    naslov = models.CharField("naslov", max_length=200)
    tekst = models.TextField("tekst", blank=True)

    # Jedno od dva je postavljeno: zadatak za vodju, posjeta za admina.
    zadatak = models.ForeignKey(
        "posjete.Zadatak",
        verbose_name="zadatak",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifikacije",
    )
    posjeta = models.ForeignKey(
        "posjete.Posjeta",
        verbose_name="posjeta",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifikacije",
    )

    procitano = models.BooleanField("pročitano", default=False)
    procitano_u = models.DateTimeField("pročitano u", null=True, blank=True)
    kreirano = models.DateTimeField("kreirano", default=timezone.now)

    class Meta:
        verbose_name = "notifikacija"
        verbose_name_plural = "notifikacije"
        ordering = ["-kreirano", "-pk"]
        indexes = [models.Index(fields=["korisnik", "procitano", "-kreirano"])]

    def __str__(self):
        return self.naslov

    @property
    def putanja(self):
        """Relativni link na zadatak ili posjetu; prazan string ako nema ni jedno."""
        if self.zadatak_id:
            return self.zadatak.get_absolute_url()
        if self.posjeta_id:
            return self.posjeta.get_absolute_url()
        return ""

    def oznaci_procitanom(self):
        if not self.procitano:
            self.procitano = True
            self.procitano_u = timezone.now()
            self.save(update_fields=["procitano", "procitano_u"])
