from django.urls import path

from . import views

app_name = "notifikacije"

urlpatterns = [
    path("obavijesti/", views.lista, name="lista"),
    path("obavijesti/procitaj-sve/", views.procitaj_sve, name="procitaj_sve"),
    path("obavijesti/<int:pk>/", views.otvori, name="otvori"),
]
