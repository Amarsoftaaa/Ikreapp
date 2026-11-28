"""
Periodični posao: podsjetnici i kašnjenja.

django-q ga pokreće svakih 15 minuta (raspored je u migraciji
0002_raspored_provjere_rokova). Ručno: `python manage.py provjeri_rokove`.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from posjete.models import Posjeta, Zadatak

from . import servisi

# Kašnjenja starija od ovoga se ne javljaju (npr. nakon dužeg zastoja servera).
NAJSTARIJE_KASNJENJE = timedelta(days=7)


def provjeri_rokove():
    sada = timezone.now()
    aktivni = Zadatak.objects.filter(posjeta__status=Posjeta.Status.AKTIVNA).select_related(
        "posjeta", "sekcija", "vodja"
    )

    podsjetnici = aktivni.filter(
        status=Zadatak.Status.NA_CEKANJU,
        podsjetnik_poslan=False,
        vodja__isnull=False,
        rok_od__lte=sada + servisi.PODSJETNIK_PRIJE,
        rok_do__gt=sada,
    )
    kasnjenja = aktivni.filter(
        status__in=Zadatak.OTVORENI,
        kasnjenje_poslano=False,
        rok_do__lt=sada,
        rok_do__gte=sada - NAJSTARIJE_KASNJENJE,
    )

    poslano = {"podsjetnici": 0, "kasnjenja": 0}
    for zadatak in podsjetnici:
        # Oznaka se postavlja uslovnim UPDATE-om: ako dva procesa rade istovremeno,
        # samo jedan dobije red i pošalje obavijest.
        with transaction.atomic():
            if Zadatak.objects.filter(pk=zadatak.pk, podsjetnik_poslan=False).update(
                podsjetnik_poslan=True
            ):
                servisi.podsjetnik(zadatak)
                poslano["podsjetnici"] += 1
    for zadatak in kasnjenja:
        with transaction.atomic():
            if Zadatak.objects.filter(pk=zadatak.pk, kasnjenje_poslano=False).update(
                kasnjenje_poslano=True
            ):
                servisi.kasnjenje(zadatak)
                poslano["kasnjenja"] += 1
    return poslano
