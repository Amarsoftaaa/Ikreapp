from django.urls import path

from . import views

app_name = "posjete"

urlpatterns = [
    path("posjete/", views.lista, name="lista"),
    path("posjete/nova/", views.nova, name="nova"),
    path("posjete/<int:pk>/", views.detalji, name="detalji"),
    path("zadaci/<int:pk>/", views.zadatak, name="zadatak"),
]
