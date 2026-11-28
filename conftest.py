import pytest


@pytest.fixture(autouse=True)
def _testne_postavke(settings):
    """Emailovi se u testovima salju odmah, u memoriju (mail.outbox)."""
    settings.EMAIL_SINHRONO = True
    settings.BASE_URL = "http://testserver"
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def admin(django_user_model):
    return django_user_model.objects.create_superuser(
        email="admin@ikre.ba", password="Tajna-lozinka-1", ime_i_prezime="Ana Admin"
    )


@pytest.fixture
def vodja(django_user_model):
    return django_user_model.objects.create_user(
        email="vodja@ikre.ba", password="Tajna-lozinka-1", ime_i_prezime="Vedad Vođa"
    )


@pytest.fixture
def admin_klijent(client, admin):
    client.force_login(admin)
    return client


@pytest.fixture
def vodja_klijent(client, vodja):
    client.force_login(vodja)
    return client
