from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from korisnici.dozvole import samo_admin
from korisnici.models import Sekcija

from . import servisi
from .forms import GostiFormSet, PosjetaForm, provjeri_sekcije, sekcije_forme
from .models import Posjeta, Zadatak


def _posjete_sa_zadacima():
    return Posjeta.objects.select_related("kreirao").prefetch_related(
        "gosti",
        Prefetch("zadaci", queryset=Zadatak.objects.select_related("sekcija", "vodja")),
    )


@samo_admin
def lista(request):
    """Privremena lista za admina; pretraga i filteri dolaze u fazi 3 (Moji upiti)."""
    sada = timezone.now()
    posjete = _posjete_sa_zadacima()
    return render(
        request,
        "posjete/lista.html",
        {
            "nadolazece": posjete.filter(datum_odlaska__gte=sada).order_by("datum_dolaska"),
            "zavrsene": posjete.filter(datum_odlaska__lt=sada).order_by("-datum_dolaska")[:20],
        },
    )


@samo_admin
def nova(request):
    sekcije = Sekcija.objects.filter(aktivna=True).select_related("vodja").order_by("naziv")
    data = request.POST if request.method == "POST" else None

    form = PosjetaForm(data)
    gosti = GostiFormSet(data, prefix="gosti")
    s_forme = sekcije_forme(sekcije, data)

    if data is not None:
        posjeta_ok = form.is_valid()
        gosti_ok = gosti.is_valid()
        izabrane = provjeri_sekcije(s_forme, form)
        if posjeta_ok and gosti_ok and izabrane and not form.non_field_errors():
            posjeta = servisi.kreiraj_posjetu(
                request.user, form.cleaned_data, gosti.gosti, izabrane
            )
            bez_vodje = [z.sekcija.naziv for z in posjeta.zadaci.all() if not z.vodja_id]
            poruka = f"Posjeta je spremljena. Zadataka: {posjeta.zadaci.count()}."
            if bez_vodje:
                poruka += f" Bez vođe (čekaju dodjelu): {', '.join(bez_vodje)}."
                messages.warning(request, poruka)
            else:
                messages.success(request, poruka)
            return redirect(posjeta)

    return render(
        request,
        "posjete/forma.html",
        {"form": form, "gosti": gosti, "sekcije_forme": s_forme},
    )


@login_required
def detalji(request, pk):
    posjeta = get_object_or_404(_posjete_sa_zadacima(), pk=pk)
    zadaci = list(posjeta.zadaci.all())
    if not request.user.je_admin:
        # Vođa vidi posjetu samo ako ima zadatak na njoj, i to samo svoje zadatke.
        zadaci = [z for z in zadaci if z.vodja_id == request.user.pk]
        if not zadaci:
            raise Http404
    return render(request, "posjete/detalji.html", {"posjeta": posjeta, "zadaci": zadaci})


@login_required
def zadatak(request, pk):
    z = get_object_or_404(
        Zadatak.objects.select_related("posjeta", "sekcija", "vodja", "odgovorio"), pk=pk
    )
    if not request.user.je_admin and z.vodja_id != request.user.pk:
        raise Http404
    return render(
        request,
        "posjete/zadatak.html",
        {
            "z": z,
            "posjeta": z.posjeta,
            "historija": z.historija.select_related("korisnik"),
        },
    )
