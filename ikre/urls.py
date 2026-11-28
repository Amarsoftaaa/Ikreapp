from django.contrib import admin
from django.urls import include, path

from . import views

admin.site.site_header = "IKRE app – tehnička administracija"
admin.site.site_title = "IKRE app"

urlpatterns = [
    path("", views.pocetna, name="pocetna"),
    path("", include("korisnici.urls")),
    path("", include("posjete.urls")),
    path("", include("notifikacije.urls")),
    # Django admin je samo za tehničko održavanje; svakodnevni rad ide kroz aplikaciju.
    path("django-admin/", admin.site.urls),
]
