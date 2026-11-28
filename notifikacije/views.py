from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Notifikacija


@login_required
def lista(request):
    obavijesti = request.user.notifikacije.select_related("zadatak", "posjeta")
    stranica = Paginator(obavijesti, 30).get_page(request.GET.get("stranica"))
    return render(request, "notifikacije/lista.html", {"stranica": stranica, "upit": ""})


@login_required
def otvori(request, pk):
    """Označi obavijest pročitanom i vodi na zadatak ili posjetu."""
    n = get_object_or_404(Notifikacija, pk=pk, korisnik=request.user)
    n.oznaci_procitanom()
    return redirect(n.putanja or "notifikacije:lista")


@login_required
@require_POST
def procitaj_sve(request):
    broj = request.user.notifikacije.filter(procitano=False).update(
        procitano=True, procitano_u=timezone.now()
    )
    if broj:
        messages.success(request, f"Označeno kao pročitano: {broj}.")
    return redirect("notifikacije:lista")
