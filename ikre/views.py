from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from posjete import upiti
from posjete.models import Posjeta
from posjete.views import kontekst_kalendara, posjete_za_korisnika


@login_required
def pocetna(request):
    """
    Home za sve: brojke, nadolazeće posjete (lista i kalendar) i zadnje
    notifikacije. Admin vidi sve posjete, vođa samo one sa svojim zadacima.
    """
    korisnik = request.user
    zadaci = upiti.aktivni_zadaci()
    if not korisnik.je_admin:
        zadaci = zadaci.filter(vodja=korisnik)

    nadolazece = (
        upiti.posjete_sa_zadacima(zadaci)
        .filter(
            pk__in=posjete_za_korisnika(korisnik).values("pk"),
            datum_odlaska__gte=timezone.now(),
            status=Posjeta.Status.AKTIVNA,
        )
        .order_by("datum_dolaska")[:5]
    )
    return render(
        request,
        "pocetna.html",
        {
            "brojke": upiti.brojke(zadaci),
            "nadolazece": nadolazece,
            "notifikacije": korisnik.notifikacije.all()[:5],
            "lista_brojki": "posjete:upiti" if korisnik.je_admin else "posjete:moje_obaveze",
            **kontekst_kalendara(request),
        },
    )
