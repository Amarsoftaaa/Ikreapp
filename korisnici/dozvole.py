"""Provjere uloga za view-ove."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied


def samo_admin(view):
    """Dekorator: stranica je dostupna samo adminima. Ostali dobiju 403."""

    @login_required
    @wraps(view)
    def omotac(request, *args, **kwargs):
        if not request.user.je_admin:
            raise PermissionDenied("Ova stranica je samo za administratore.")
        return view(request, *args, **kwargs)

    return omotac


def samo_vodja(view):
    """Dekorator: stranica je dostupna samo vođama sekcija."""

    @login_required
    @wraps(view)
    def omotac(request, *args, **kwargs):
        if not request.user.je_vodja:
            raise PermissionDenied("Ova stranica je samo za vođe sekcija.")
        return view(request, *args, **kwargs)

    return omotac


class SamoAdminMixin(LoginRequiredMixin):
    """Isto kao `samo_admin`, za view-ove zasnovane na klasama."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.je_admin:
            raise PermissionDenied("Ova stranica je samo za administratore.")
        return super().dispatch(request, *args, **kwargs)
