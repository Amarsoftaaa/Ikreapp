from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.shortcuts import render
from django.utils import timezone

from posjete.models import Posjeta, Zadatak


@login_required
def pocetna(request):
    """
    Privremena početna: admin vidi nadolazeće posjete, vođa svoje otvorene
    zadatke. Brojke, kalendar i notifikacije dolaze u fazi 3.
    """
    sada = timezone.now()
    kontekst = {}
    if request.user.je_admin:
        kontekst["posjete"] = (
            Posjeta.objects.filter(status=Posjeta.Status.AKTIVNA, datum_odlaska__gte=sada)
            .prefetch_related(
                "gosti", Prefetch("zadaci", queryset=Zadatak.objects.select_related("sekcija"))
            )
            .order_by("datum_dolaska")[:5]
        )
    else:
        kontekst["zadaci"] = (
            Zadatak.objects.filter(
                vodja=request.user,
                posjeta__status=Posjeta.Status.AKTIVNA,
                posjeta__datum_odlaska__gte=sada,
            )
            .exclude(status=Zadatak.Status.OTKAZANO)
            .select_related("posjeta", "sekcija")
            .prefetch_related("posjeta__gosti")
            .order_by("rok_do")
        )
    return render(request, "pocetna.html", kontekst)
