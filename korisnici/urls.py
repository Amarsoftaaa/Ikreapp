from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "korisnici"

urlpatterns = [
    # Prijava i lozinka
    path("prijava/", views.PrijavaView.as_view(), name="prijava"),
    path("odjava/", auth_views.LogoutView.as_view(), name="odjava"),
    path(
        "zaboravljena-lozinka/",
        views.ZaboravljenaLozinkaView.as_view(),
        name="zaboravljena_lozinka",
    ),
    path(
        "zaboravljena-lozinka/poslano/",
        views.ZaboravljenaLozinkaPoslanoView.as_view(),
        name="zaboravljena_lozinka_poslano",
    ),
    path(
        "lozinka/<uidb64>/<token>/",
        views.PostaviLozinkuView.as_view(),
        name="postavi_lozinku",
    ),
    path("promjena-lozinke/", views.PromjenaLozinkeView.as_view(), name="promjena_lozinke"),
    # Administracija
    path("administracija/vodje/", views.vodje, name="vodje"),
    path("administracija/vodje/novi/", views.vodja_novi, name="vodja_novi"),
    path("administracija/vodje/<int:pk>/", views.vodja_izmjena, name="vodja_izmjena"),
    path(
        "administracija/vodje/<int:pk>/deaktivacija/",
        views.vodja_deaktivacija,
        name="vodja_deaktivacija",
    ),
    path(
        "administracija/vodje/<int:pk>/aktivacija/",
        views.vodja_aktivacija,
        name="vodja_aktivacija",
    ),
    path(
        "administracija/vodje/<int:pk>/pozivnica/",
        views.vodja_pozivnica,
        name="vodja_pozivnica",
    ),
    path("administracija/sekcije/", views.sekcije, name="sekcije"),
    path("administracija/sekcije/nova/", views.sekcija_forma, name="sekcija_nova"),
    path("administracija/sekcije/<int:pk>/", views.sekcija_forma, name="sekcija_izmjena"),
]
