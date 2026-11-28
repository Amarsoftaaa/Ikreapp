from django.contrib import admin

from .models import Gost, HistorijaZadatka, Posjeta, Zadatak


class GostInline(admin.TabularInline):
    model = Gost
    extra = 0


class ZadatakInline(admin.TabularInline):
    model = Zadatak
    extra = 0
    fields = ["sekcija", "vodja", "rok_od", "rok_do", "status"]
    readonly_fields = fields
    can_delete = False
    show_change_link = True


@admin.register(Posjeta)
class PosjetaAdmin(admin.ModelAdmin):
    list_display = ["__str__", "datum_dolaska", "datum_odlaska", "status", "kreirao"]
    list_filter = ["status"]
    search_fields = ["gosti__ime_i_prezime", "razlog"]
    date_hierarchy = "datum_dolaska"
    inlines = [GostInline, ZadatakInline]


class HistorijaInline(admin.TabularInline):
    model = HistorijaZadatka
    extra = 0
    can_delete = False
    readonly_fields = ["kreirano", "korisnik", "akcija", "stari_status", "novi_status", "komentar"]
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Zadatak)
class ZadatakAdmin(admin.ModelAdmin):
    list_display = ["posjeta", "sekcija", "vodja", "rok_do", "status"]
    list_filter = ["status", "sekcija"]
    inlines = [HistorijaInline]
