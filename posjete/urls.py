from django.urls import path

from . import views

app_name = "posjete"

urlpatterns = [
    path("posjete/", views.upiti, name="upiti"),
    path("posjete/nova/", views.nova, name="nova"),
    path("posjete/<int:pk>/", views.detalji, name="detalji"),
    path("posjete/<int:pk>/izmjena/", views.izmjena, name="izmjena"),
    path("posjete/<int:pk>/otkazivanje/", views.otkazivanje, name="otkazivanje"),
    path("zadaci/<int:pk>/", views.zadatak, name="zadatak"),
    path("moje-obaveze/", views.moje_obaveze, name="moje_obaveze"),
    path("historija/", views.historija, name="historija"),
    path("kalendar/", views.kalendar, name="kalendar"),
]
