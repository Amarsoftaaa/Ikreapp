from django.db import migrations

# Sekcije s kojima projekt pocinje. Nove se dodaju kroz Administraciju,
# a ne ovdje - ova migracija je samo pocetno stanje prazne baze.
POCETNE_SEKCIJE = [
    "Čišćenje",
    "Kolači",
    "Dekoracije",
    "Hotel",
    "Prevoz",
]


def dodaj_sekcije(apps, schema_editor):
    Sekcija = apps.get_model("korisnici", "Sekcija")
    for naziv in POCETNE_SEKCIJE:
        Sekcija.objects.get_or_create(naziv=naziv)


def ukloni_sekcije(apps, schema_editor):
    """Brise samo sekcije koje nikad nisu bile upotrijebljene na posjeti."""
    Sekcija = apps.get_model("korisnici", "Sekcija")
    Sekcija.objects.filter(naziv__in=POCETNE_SEKCIJE, zadaci__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("korisnici", "0001_initial"),
        ("posjete", "0001_initial"),  # zbog provjere zadaci__isnull pri vracanju
    ]

    operations = [
        migrations.RunPython(dodaj_sekcije, ukloni_sekcije),
    ]
