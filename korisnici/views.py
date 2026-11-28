from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from . import servisi
from .dozvole import samo_admin
from .forms import (
    PostaviLozinkuForm,
    PrijavaForm,
    PromjenaLozinkeForm,
    SekcijaForm,
    VodjaForm,
    ZaboravljenaLozinkaForm,
)
from .models import Korisnik, Sekcija

# --- Prijava i lozinka -----------------------------------------------------


class PrijavaView(auth_views.LoginView):
    form_class = PrijavaForm
    template_name = "korisnici/prijava.html"
    redirect_authenticated_user = True


class ZaboravljenaLozinkaView(auth_views.PasswordResetView):
    form_class = ZaboravljenaLozinkaForm
    template_name = "korisnici/zaboravljena_lozinka.html"
    success_url = reverse_lazy("korisnici:zaboravljena_lozinka_poslano")


class ZaboravljenaLozinkaPoslanoView(auth_views.PasswordResetDoneView):
    template_name = "korisnici/zaboravljena_lozinka_poslano.html"


class PostaviLozinkuView(auth_views.PasswordResetConfirmView):
    """Isti link služi za prvu lozinku (pozivnica) i za reset zaboravljene."""

    form_class = PostaviLozinkuForm
    template_name = "korisnici/postavi_lozinku.html"
    post_reset_login = True
    success_url = reverse_lazy("pocetna")

    def form_valid(self, form):
        odgovor = super().form_valid(form)
        messages.success(self.request, "Lozinka je postavljena. Dobro došli!")
        return odgovor


class PromjenaLozinkeView(auth_views.PasswordChangeView):
    form_class = PromjenaLozinkeForm
    template_name = "korisnici/promjena_lozinke.html"
    success_url = reverse_lazy("pocetna")

    def form_valid(self, form):
        odgovor = super().form_valid(form)
        messages.success(self.request, "Lozinka je promijenjena.")
        return odgovor


# --- Administracija: vođe --------------------------------------------------


@samo_admin
def vodje(request):
    lista = (
        Korisnik.objects.filter(uloga=Korisnik.Uloga.VODJA)
        .prefetch_related(Prefetch("sekcije", queryset=Sekcija.objects.order_by("naziv")))
        .order_by("-is_active", "ime_i_prezime")
    )
    bez_vodje = Sekcija.objects.filter(aktivna=True).filter(
        Q(vodja__isnull=True) | Q(vodja__is_active=False)
    )
    return render(
        request,
        "korisnici/vodje.html",
        {"vodje": lista, "sekcije_bez_vodje": bez_vodje},
    )


@samo_admin
def vodja_novi(request):
    form = VodjaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            vodja = Korisnik.objects.create_user(
                email=form.cleaned_data["email"],
                ime_i_prezime=form.cleaned_data["ime_i_prezime"],
                telefon=form.cleaned_data["telefon"],
                uloga=Korisnik.Uloga.VODJA,
            )
            servisi.postavi_sekcije_vodje(vodja, form.cleaned_data["sekcije"], request.user)
            transaction.on_commit(lambda: servisi.posalji_pozivnicu(vodja, request.user))
        messages.success(
            request, f"Dodan je vođa {vodja}. Pozivnica s linkom za lozinku poslana je na {vodja.email}."
        )
        return redirect("korisnici:vodje")
    return render(request, "korisnici/vodja_forma.html", {"form": form, "naslov": "Novi vođa"})


@samo_admin
def vodja_izmjena(request, pk):
    vodja = get_object_or_404(Korisnik, pk=pk, uloga=Korisnik.Uloga.VODJA)
    form = VodjaForm(request.POST or None, instance=vodja)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            servisi.postavi_sekcije_vodje(vodja, form.cleaned_data["sekcije"], request.user)
        messages.success(request, f"Podaci za {vodja} su spremljeni.")
        return redirect("korisnici:vodje")
    return render(
        request,
        "korisnici/vodja_forma.html",
        {"form": form, "vodja": vodja, "naslov": f"Izmjena: {vodja}"},
    )


@samo_admin
def vodja_deaktivacija(request, pk):
    vodja = get_object_or_404(Korisnik, pk=pk, uloga=Korisnik.Uloga.VODJA, is_active=True)
    if request.method == "POST":
        sekcije = servisi.deaktiviraj_vodju(vodja, request.user)
        poruka = f"Vođa {vodja} je deaktiviran."
        if sekcije:
            nazivi = ", ".join(s.naziv for s in sekcije)
            poruka += f" Sekcije bez vođe: {nazivi}. Dodijelite im novog vođu."
        messages.warning(request, poruka)
        return redirect("korisnici:vodje")
    return render(request, "korisnici/vodja_deaktivacija.html", {"vodja": vodja})


@samo_admin
@require_POST
def vodja_aktivacija(request, pk):
    vodja = get_object_or_404(Korisnik, pk=pk, uloga=Korisnik.Uloga.VODJA, is_active=False)
    servisi.aktiviraj_vodju(vodja)
    messages.success(request, f"Vođa {vodja} je ponovo aktivan. Dodijelite sekcije ako treba.")
    return redirect("korisnici:vodja_izmjena", pk=vodja.pk)


@samo_admin
@require_POST
def vodja_pozivnica(request, pk):
    vodja = get_object_or_404(Korisnik, pk=pk, uloga=Korisnik.Uloga.VODJA, is_active=True)
    servisi.posalji_pozivnicu(vodja, request.user)
    messages.success(request, f"Nova pozivnica je poslana na {vodja.email}.")
    return redirect("korisnici:vodje")


# --- Administracija: sekcije -----------------------------------------------


@samo_admin
def sekcije(request):
    lista = Sekcija.objects.select_related("vodja").annotate(broj_zadataka=Count("zadaci"))
    return render(request, "korisnici/sekcije.html", {"sekcije": lista})


@samo_admin
def sekcija_forma(request, pk=None):
    sekcija = get_object_or_404(Sekcija, pk=pk) if pk else Sekcija()
    form = SekcijaForm(request.POST or None, instance=sekcija)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            sekcija = form.save()
            prebaceni = servisi.dodijeli_vodju(sekcija, form.cleaned_data["vodja"], request.user)
        poruka = f"Sekcija „{sekcija}“ je spremljena."
        if prebaceni:
            poruka += f" Otvoreni zadaci prebačeni na novog vođu: {len(prebaceni)}."
        messages.success(request, poruka)
        return redirect("korisnici:sekcije")
    naslov = f"Izmjena: {sekcija}" if pk else "Nova sekcija"
    return render(
        request, "korisnici/sekcija_forma.html", {"form": form, "sekcija": sekcija, "naslov": naslov}
    )
