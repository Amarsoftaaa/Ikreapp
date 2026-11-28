from django.contrib import admin

from .models import Notifikacija


@admin.register(Notifikacija)
class NotifikacijaAdmin(admin.ModelAdmin):
    list_display = ["naslov", "korisnik", "tip", "procitano", "kreirano"]
    list_filter = ["tip", "procitano"]
    search_fields = ["naslov", "korisnik__email"]
