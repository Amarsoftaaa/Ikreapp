from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from korisnici.dozvole import samo_admin, samo_vodja
from korisnici.models import Sekcija

from . import servisi
from . import upiti as upiti_db
from .forms import (
    GostiFormSet,
    OdgovorForm,
    PosjetaForm,
    UpitiForm,
    provjeri_sekcije,
    sekcije_forme,
)
from .models import Posjeta, Zadatak


def _je_htmx(request):
    return request.headers.get("HX-Request") == "true"


def _stranica(request, queryset, po_stranici=20):
    """Paginacija + querystring bez `stranica`, za linkove na druge stranice."""
    stranica = Paginator(queryset, po_stranici).get_page(request.GET.get("stranica"))
    upit = request.GET.copy()
    upit.pop("stranica", None)
    return stranica, upit.urlencode()


# --- Upiti (admin) ---------------------------------------------------------


@samo_admin
def upiti(request):
    """Sve posjete svih admina, s pretragom i filterima. Rezultati se osvježavaju preko HTMX-a."""
    form = UpitiForm(request.GET or None)
    filteri = {"stanje": "nadolazece"}
    if form.is_bound and form.is_valid():
        c = form.cleaned_data
        filteri = {
            "stanje": c["stanje"] or "nadolazece",
            "tekst": c["q"].strip(),
            "od": c["od"],
            "do": c["do"],
            "kreirao": request.user if c["samo_moje"] else None,
            "status_zadatka": c["status"],
        }
    posjete = upiti_db.filtriraj_posjete(upiti_db.posjete_sa_zadacima(), **filteri)
    stranica, upit = _stranica(request, posjete)
    # Koliko je filtera promijenjeno u odnosu na zadano (za "Očisti filtere").
    broj_filtera = sum(
        [
            bool(filteri.get("tekst")),
            filteri["stanje"] != "nadolazece",
            bool(filteri.get("status_zadatka")),
            bool(filteri.get("od")),
            bool(filteri.get("do")),
            bool(filteri.get("kreirao")),
        ]
    )
    kontekst = {"form": form, "stranica": stranica, "upit": upit, "broj_filtera": broj_filtera}
    sablon = "posjete/_upiti_rezultati.html" if _je_htmx(request) else "posjete/upiti.html"
    return render(request, sablon, kontekst)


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


@samo_admin
def izmjena(request, pk):
    posjeta = get_object_or_404(Posjeta.objects.prefetch_related("gosti"), pk=pk)
    if posjeta.je_otkazana or posjeta.je_zavrsena:
        messages.error(request, "Otkazana ili završena posjeta se ne može mijenjati.")
        return redirect(posjeta)

    zadaci = {z.sekcija_id: z for z in posjeta.zadaci.select_related("sekcija", "vodja")}
    # Aktivne sekcije + one koje su već na posjeti (i ako su u međuvremenu deaktivirane).
    sekcije = (
        Sekcija.objects.filter(Q(aktivna=True) | Q(pk__in=zadaci.keys()))
        .select_related("vodja")
        .order_by("naziv")
    )
    data = request.POST if request.method == "POST" else None
    form = PosjetaForm(data, instance=posjeta)
    gosti = GostiFormSet(
        data,
        prefix="gosti",
        initial=[
            {"ime_i_prezime": g.ime_i_prezime, "institucija": g.institucija, "funkcija": g.funkcija}
            for g in posjeta.gosti.all()
        ],
    )
    s_forme = sekcije_forme(sekcije, data, zadaci)

    if data is not None:
        posjeta_ok = form.is_valid()
        gosti_ok = gosti.is_valid()
        izabrane = provjeri_sekcije(s_forme, form)
        if posjeta_ok and gosti_ok and izabrane:
            # Forma je vec upisala vrijednosti u instancu; servis poredi sa stanjem iz baze.
            podaci = {polje: form.cleaned_data[polje] for polje in servisi.POLJA_POSJETE}
            try:
                dogadjaji = servisi.izmijeni_posjetu(
                    posjeta, request.user, podaci, gosti.gosti, izabrane
                )
            except servisi.IzmjenaNijeMoguca as greska:
                messages.error(request, str(greska))
                return redirect(posjeta)
            messages.success(request, opis_izmjena(dogadjaji))
            return redirect(posjeta)

    return render(
        request,
        "posjete/forma.html",
        {"form": form, "gosti": gosti, "sekcije_forme": s_forme, "posjeta": posjeta},
    )


def opis_izmjena(dogadjaji):
    """Poruka adminu nakon izmjene, npr. "Spremljeno. Na čekanje vraćeno: Kolači."."""
    dijelovi = []
    for kljuc, naziv in [
        ("izmijenjene", "Na čekanje vraćeno"),
        ("nove", "Dodano"),
        ("uklonjene", "Otkazano"),
    ]:
        if dogadjaji[kljuc]:
            dijelovi.append(f"{naziv}: {', '.join(z.sekcija.naziv for z in dogadjaji[kljuc])}.")
    if not dijelovi:
        return "Nije bilo izmjena."
    return "Izmjene su spremljene. " + " ".join(dijelovi)


@samo_admin
def otkazivanje(request, pk):
    posjeta = get_object_or_404(upiti_db.posjete_sa_zadacima(), pk=pk)
    if posjeta.je_otkazana or posjeta.je_zavrsena:
        messages.error(request, "Posjeta je već otkazana ili završena.")
        return redirect(posjeta)
    if request.method == "POST":
        try:
            otkazani = servisi.otkazi_posjetu(posjeta, request.user, request.POST.get("razlog", ""))
        except servisi.IzmjenaNijeMoguca as greska:
            messages.error(request, str(greska))
        else:
            messages.warning(request, f"Posjeta je otkazana. Otkazanih zadataka: {len(otkazani)}.")
        return redirect(posjeta)
    aktivni = [z for z in posjeta.zadaci.all() if z.status != Zadatak.Status.OTKAZANO]
    return render(request, "posjete/otkazivanje.html", {"posjeta": posjeta, "zadaci": aktivni})


@login_required
def detalji(request, pk):
    posjeta = get_object_or_404(upiti_db.posjete_sa_zadacima(), pk=pk)
    zadaci = list(posjeta.zadaci.all())
    if not request.user.je_admin:
        # Vođa vidi posjetu samo ako ima zadatak na njoj, i to samo svoje zadatke.
        zadaci = [z for z in zadaci if z.vodja_id == request.user.pk]
        if not zadaci:
            raise Http404
    return render(request, "posjete/detalji.html", {"posjeta": posjeta, "zadaci": zadaci})


@login_required
def zadatak(request, pk):
    """
    Detalji zadatka i odgovor vođe.

    POST preko HTMX-a vraća samo osvježeni dio: blok odgovora na stranici
    zadatka, ili cijelu karticu kad je poslano iz liste "Moje obaveze"
    (`prikaz=kartica`).
    """
    z = get_object_or_404(
        Zadatak.objects.select_related("posjeta", "sekcija", "vodja", "odgovorio"), pk=pk
    )
    je_vodja_zadatka = z.vodja_id == request.user.pk
    htmx = _je_htmx(request)
    kartica = request.POST.get("prikaz") == "kartica"
    if not request.user.je_admin and not je_vodja_zadatka:
        raise Http404
    # Ko otvori zadatak (npr. iz emaila), vidio je i obavijesti o njemu.
    request.user.notifikacije.filter(zadatak=z, procitano=False).update(
        procitano=True, procitano_u=timezone.now()
    )

    form = OdgovorForm()
    spremljeno = False
    if request.method == "POST":
        if not je_vodja_zadatka:
            raise PermissionDenied("Odgovara samo vođa sekcije.")
        form = OdgovorForm(request.POST)
        if form.is_valid():
            try:
                spremljeno = servisi.odgovori(
                    z, request.user, form.cleaned_data["status"], form.cleaned_data["komentar"]
                )
            except servisi.OdgovorNijeMoguc as greska:
                messages.error(request, str(greska))
            else:
                if spremljeno and not kartica:
                    messages.success(request, "Odgovor je spremljen.")
                form = OdgovorForm()
            z.refresh_from_db()
            if not htmx:
                return redirect(z)

    if not form.is_bound:
        form = OdgovorForm(initial={"komentar": z.komentar})
    kontekst = {
        "z": z,
        "posjeta": z.posjeta,
        "form": form,
        "moze_odgovoriti": je_vodja_zadatka and z.moze_odgovoriti,
        "otvori_formu": form.is_bound or z.status == Zadatak.Status.NA_CEKANJU,
        "htmx": htmx,
        "spremljeno": spremljeno,
    }
    if htmx and kartica:
        return render(request, "posjete/_obaveza_kartica.html", kontekst)
    kontekst["historija"] = z.historija.select_related("korisnik")
    if htmx:
        return render(request, "posjete/_zadatak_odgovor.html", kontekst)
    return render(request, "posjete/zadatak.html", kontekst)


# --- Vođa: Moje obaveze i Historija ----------------------------------------


@samo_vodja
def moje_obaveze(request):
    """Zadaci vođe na posjetama koje nisu završile, s filterom po statusu i sekciji."""
    filter_ = request.GET.get("status", "otvoreni")
    if filter_ not in upiti_db.FILTERI_OBAVEZA:
        filter_ = "otvoreni"

    svi = (
        upiti_db.aktivni_zadaci()
        .filter(vodja=request.user)
        .select_related("posjeta", "sekcija", "odgovorio")
        .prefetch_related("posjeta__gosti")
    )
    sekcije = Sekcija.objects.filter(pk__in=svi.values("sekcija")).order_by("naziv")
    sekcija = request.GET.get("sekcija", "")
    if sekcija.isdigit():
        svi = svi.filter(sekcija_id=int(sekcija))

    zadaci = upiti_db.filtriraj_zadatke(svi, filter_).order_by("rok_do")
    filteri = [
        (kljuc, naziv, upiti_db.filtriraj_zadatke(svi, kljuc).count())
        for kljuc, (naziv, _) in upiti_db.FILTERI_OBAVEZA.items()
    ]
    return render(
        request,
        "posjete/moje_obaveze.html",
        {
            "zadaci": zadaci,
            "filteri": filteri,
            "aktivni_filter": filter_,
            "sekcije": sekcije,
            "aktivna_sekcija": sekcija,
        },
    )


@samo_vodja
def historija(request):
    """Završene i otkazane posjete u kojima je vođa imao zadatak. Samo za čitanje."""
    moji = Zadatak.objects.filter(vodja=request.user)
    sada = timezone.now()
    posjete = (
        upiti_db.posjete_sa_zadacima(moji)
        .filter(pk__in=moji.values("posjeta"))
        .filter(Q(datum_odlaska__lt=sada) | Q(status=Posjeta.Status.OTKAZANA))
        .order_by("-datum_dolaska")
    )
    stranica, upit = _stranica(request, posjete)
    return render(request, "posjete/historija.html", {"stranica": stranica, "upit": upit})


# --- Kalendar (dio početne) ------------------------------------------------


def posjete_za_korisnika(korisnik):
    """Admin vidi sve aktivne posjete, vođa samo one na kojima ima zadatak."""
    posjete = Posjeta.objects.filter(status=Posjeta.Status.AKTIVNA).prefetch_related("gosti")
    if not korisnik.je_admin:
        posjete = posjete.filter(zadaci__vodja=korisnik).distinct()
    return posjete


@login_required
def kalendar(request):
    """Mjesečni kalendar; HTMX ga mijenja pri listanju mjeseci i izboru dana."""
    return render(request, "posjete/_kalendar.html", kontekst_kalendara(request))


def kontekst_kalendara(request):
    prvi = upiti_db.procitaj_mjesec(request.GET.get("mjesec"))
    sedmice = upiti_db.kalendar_mjeseca(
        prvi.year, prvi.month, posjete_za_korisnika(request.user)
    )
    izabrani = request.GET.get("dan", "")
    dan_posjete = None
    for sedmica in sedmice:
        for d in sedmica:
            if d["datum"].isoformat() == izabrani:
                dan_posjete = d
    prethodni = (prvi - timedelta(days=1)).replace(day=1)
    sljedeci = (prvi + timedelta(days=32)).replace(day=1)
    return {
        "mjesec": prvi,
        "sedmice": sedmice,
        "izabrani_dan": dan_posjete,
        "prethodni": prethodni.strftime("%Y-%m"),
        "sljedeci": sljedeci.strftime("%Y-%m"),
        "dani_u_sedmici": ["Pon", "Uto", "Sri", "Čet", "Pet", "Sub", "Ned"],
    }
