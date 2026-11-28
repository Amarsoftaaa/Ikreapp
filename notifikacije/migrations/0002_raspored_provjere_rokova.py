from django.db import migrations

IME = "Provjera rokova (podsjetnici i kašnjenja)"


def dodaj_raspored(apps, schema_editor):
    Schedule = apps.get_model("django_q", "Schedule")
    Schedule.objects.update_or_create(
        name=IME,
        defaults={
            "func": "notifikacije.zadaci.provjeri_rokove",
            "schedule_type": "I",  # Schedule.MINUTES
            "minutes": 15,
            "repeats": -1,  # zauvijek
        },
    )


def ukloni_raspored(apps, schema_editor):
    apps.get_model("django_q", "Schedule").objects.filter(name=IME).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("notifikacije", "0001_initial"),
        ("django_q", "0019_alter_task_options_alter_ormq_key_alter_ormq_lock_and_more"),
    ]

    operations = [migrations.RunPython(dodaj_raspored, ukloni_raspored)]
