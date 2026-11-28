"""
Upiti nad posjetama i zadacima koje dijele dashboard ekrani.

"Kasni" i "završena" se ne čuvaju u bazi, pa se ovdje prevode u uslove
nad `rok_do` i `datum_odlaska`.
"""

import calendar
from datetime import date, datetime, time, timedelta

from django.db.models import Count, Exists, OuterRef, Prefetch, Q
from django.utils import timezone

from .models import Posjeta, Zadatak

# --- Zadaci ----------------------------------------------------------------


def q_kasni(prefiks=""):
    """Uslov "zadatak kasni"; `prefiks` je npr. "zadaci__" kad se filtrira posjeta."""
    return Q(**{f"{prefiks}status__in": Zadatak.OTVORENI, f"{prefiks}rok_do__lt": timezone.now()})


def aktivni_zadaci():
    """Zadaci posjeta koje nisu otkazane ni završene, bez otkazanih zadataka."""
    return Zadatak.objects.filter(
        posjeta__status=Posjeta.Status.AKTIVNA,
        posjeta__datum_odlaska__gte=timezone.now(),
    ).exclude(status=Zadatak.Status.OTKAZANO)


def brojke(zadaci):
    """Brojevi za kartice na početnoj, jednim upitom."""
    return zadaci.aggregate(
        na_cekanju=Count("pk", filter=Q(status=Zadatak.Status.NA_CEKANJU)),
        u_procesu=Count("pk", filter=Q(status=Zadatak.Status.U_PROCESU)),
        kasni=Count("pk", filter=q_kasni()),
        nije_obavljeno=Count("pk", filter=Q(status=Zadatak.Status.NIJE_OBAVLJENO)),
    )


# Filteri za "Moje obaveze": ključ iz URL-a -> (naziv, uslov)
FILTERI_OBAVEZA = {
    "otvoreni": ("Otvoreni", Q(status__in=Zadatak.OTVORENI)),
    "na_cekanju": ("Na čekanju", Q(status=Zadatak.Status.NA_CEKANJU)),
    "u_procesu": ("U procesu", Q(status=Zadatak.Status.U_PROCESU)),
    "kasni": ("Kasni", None),  # računa se u trenutku upita
    "obavljeno": ("Obavljeno", Q(status=Zadatak.Status.OBAVLJENO)),
    "nije_obavljeno": ("Nije obavljeno", Q(status=Zadatak.Status.NIJE_OBAVLJENO)),
    "sve": ("Sve", Q()),
}


def filtriraj_zadatke(zadaci, kljuc):
    if kljuc == "kasni":
        return zadaci.filter(q_kasni())
    return zadaci.filter(FILTERI_OBAVEZA[kljuc][1])


# --- Posjete ---------------------------------------------------------------


def posjete_sa_zadacima(zadaci=None):
    """Posjete s gostima i zadacima, bez dodatnih upita u šablonu."""
    zadaci = zadaci if zadaci is not None else Zadatak.objects.all()
    return Posjeta.objects.select_related("kreirao").prefetch_related(
        "gosti",
        Prefetch("zadaci", queryset=zadaci.select_related("sekcija", "vodja")),
    )


STANJA_POSJETE = {
    "nadolazece": "Nadolazeće i u toku",
    "zavrsene": "Završene",
    "otkazane": "Otkazane",
    "sve": "Sve",
}

STATUSI_U_POSJETI = {
    "": "Bilo koji status",
    "na_cekanju": "Ima: na čekanju",
    "u_procesu": "Ima: u procesu",
    "kasni": "Ima: kasni",
    "nije_obavljeno": "Ima: nije obavljeno",
}


def filtriraj_posjete(posjete, stanje="nadolazece", tekst="", od=None, do=None, kreirao=None,
                      status_zadatka=""):
    """
    Filteri za "Upiti" (admin).

    - `stanje`: nadolazece / zavrsene / otkazane / sve
    - `tekst`: ime ili institucija gosta, razlog, lokacija
    - `od`, `do`: datumi (date); posjeta se računa ako bar dijelom pada u period
    - `kreirao`: samo posjete ovog admina
    - `status_zadatka`: posjeta ima bar jedan zadatak u tom stanju
    """
    sada = timezone.now()
    if stanje == "nadolazece":
        posjete = posjete.filter(status=Posjeta.Status.AKTIVNA, datum_odlaska__gte=sada)
    elif stanje == "zavrsene":
        posjete = posjete.filter(status=Posjeta.Status.AKTIVNA, datum_odlaska__lt=sada)
    elif stanje == "otkazane":
        posjete = posjete.filter(status=Posjeta.Status.OTKAZANA)

    if tekst:
        gost = Q(gosti__ime_i_prezime__icontains=tekst) | Q(gosti__institucija__icontains=tekst)
        posjete = posjete.filter(
            Q(pk__in=Posjeta.objects.filter(gost).values("pk"))
            | Q(razlog__icontains=tekst)
            | Q(lokacija__icontains=tekst)
        )
    if od:
        posjete = posjete.filter(datum_odlaska__gte=pocetak_dana(od))
    if do:
        posjete = posjete.filter(datum_dolaska__lt=pocetak_dana(do + timedelta(days=1)))
    if kreirao:
        posjete = posjete.filter(kreirao=kreirao)

    if status_zadatka:
        if status_zadatka == "kasni":
            uslov = q_kasni()
        else:
            uslov = Q(status=status_zadatka.upper())
        posjete = posjete.filter(
            Exists(Zadatak.objects.filter(uslov, posjeta=OuterRef("pk")))
        )

    if stanje in ("zavrsene", "otkazane", "sve"):
        return posjete.order_by("-datum_dolaska")
    return posjete.order_by("datum_dolaska")


# --- Kalendar --------------------------------------------------------------


def pocetak_dana(dan):
    return timezone.make_aware(datetime.combine(dan, time.min))


def kalendar_mjeseca(godina, mjesec, posjete):
    """
    Sedmice mjeseca (od ponedjeljka) s posjetama po danu.

    Posjeta koja traje više dana pojavljuje se na svakom danu.
    Vraća listu sedmica; svaki dan je dict: datum, u_mjesecu, danas, posjete.
    """
    sedmice = calendar.Calendar(firstweekday=0).monthdatescalendar(godina, mjesec)
    prvi, zadnji = sedmice[0][0], sedmice[-1][-1]
    posjete = posjete.filter(
        datum_dolaska__lt=pocetak_dana(zadnji + timedelta(days=1)),
        datum_odlaska__gte=pocetak_dana(prvi),
    )

    po_danu = {}
    for p in posjete:
        dan = max(timezone.localdate(p.datum_dolaska), prvi)
        kraj = min(timezone.localdate(p.datum_odlaska), zadnji)
        while dan <= kraj:
            po_danu.setdefault(dan, []).append(p)
            dan += timedelta(days=1)

    danas = timezone.localdate()
    return [
        [
            {
                "datum": d,
                "u_mjesecu": d.month == mjesec,
                "danas": d == danas,
                "posjete": po_danu.get(d, []),
            }
            for d in sedmica
        ]
        for sedmica in sedmice
    ]


def procitaj_mjesec(vrijednost):
    """"2026-12" -> date(2026, 12, 1); neispravno ili prazno -> tekući mjesec."""
    try:
        godina, mjesec = (int(x) for x in vrijednost.split("-"))
        return date(godina, mjesec, 1)
    except (AttributeError, ValueError):
        return timezone.localdate().replace(day=1)
