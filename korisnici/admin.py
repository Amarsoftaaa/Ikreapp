from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Korisnik, Sekcija


@admin.register(Korisnik)
class KorisnikAdmin(UserAdmin):
    """Korisnici bez korisnickog imena - prijava je emailom."""

    ordering = ["ime_i_prezime"]
    list_display = ["ime_i_prezime", "email", "uloga", "is_active", "kreirano"]
    list_filter = ["uloga", "is_active"]
    search_fields = ["ime_i_prezime", "email"]
    readonly_fields = ["kreirano", "izmijenjeno", "last_login"]

    fieldsets = [
        (None, {"fields": ["email", "password"]}),
        ("Podaci", {"fields": ["ime_i_prezime", "telefon", "uloga"]}),
        ("Pristup", {"fields": ["is_active", "is_staff", "is_superuser"]}),
        ("Datumi", {"fields": ["last_login", "kreirano", "izmijenjeno"]}),
    ]
    add_fieldsets = [
        (
            None,
            {
                "classes": ["wide"],
                "fields": ["email", "ime_i_prezime", "uloga", "password1", "password2"],
            },
        ),
    ]
    filter_horizontal = []


@admin.register(Sekcija)
class SekcijaAdmin(admin.ModelAdmin):
    list_display = ["naziv", "vodja", "aktivna"]
    list_filter = ["aktivna"]
    search_fields = ["naziv"]
