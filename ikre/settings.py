"""
Postavke za IKRE app.

Sve sto se razlikuje izmedu razvoja i produkcije cita se iz `.env` fajla
(vidi `.env.example`). Bez `.env` aplikacija radi na SQLite bazi s
emailovima koji se ispisuju u terminal - dovoljno za razvoj.
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    DATABASE_URL=(str, ""),
    EMAIL_PORT=(int, 587),
    EMAIL_USE_TLS=(bool, True),
    SECURE_SSL_REDIRECT=(bool, False),
    CSRF_TRUSTED_ORIGINS=(list, []),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="nesigurni-kljuc-samo-za-razvoj")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

# Puna adresa aplikacije - koristi se za linkove u emailovima, gdje nema zahtjeva
# iz kojeg bi se domena izvela.
BASE_URL = env("BASE_URL", default="http://127.0.0.1:8000")


# --- Aplikacije ------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_q",
    "korisnici",
    "posjete",
    "notifikacije",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "ikre.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "notifikacije.context_processors.obavijesti",
            ],
        },
    },
]

WSGI_APPLICATION = "ikre.wsgi.application"


# --- Baza podataka ---------------------------------------------------------

if env("DATABASE_URL"):
    DATABASES = {"default": env.db("DATABASE_URL")}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# --- Korisnici i prijava ---------------------------------------------------

AUTH_USER_MODEL = "korisnici.Korisnik"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "korisnici:prijava"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "korisnici:prijava"

# Rok za link iz pozivnog emaila i za reset lozinke: 3 dana.
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24 * 3


# --- Jezik, vrijeme i formati ----------------------------------------------

LANGUAGE_CODE = "bs"
TIME_ZONE = "Europe/Sarajevo"
USE_I18N = True
USE_TZ = True

# Vlastiti formati datuma: 03.12.2026. 08:00
FORMAT_MODULE_PATH = ["ikre.formats"]


# --- Statika ---------------------------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}


# --- Email -----------------------------------------------------------------

EMAIL_BACKEND = env(
    "EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env("EMAIL_PORT")
EMAIL_USE_TLS = env("EMAIL_USE_TLS")
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="IKRE app <obavijesti@example.com>")

# True: email se salje odmah, bez pokrenutog `manage.py qcluster`.
# U produkciji False - emailovi idu u pozadinski red.
EMAIL_SINHRONO = env.bool("EMAIL_SINHRONO", default=DEBUG)


# --- Pozadinski poslovi (django-q2) ----------------------------------------

Q_CLUSTER = {
    "name": "ikre",
    "workers": 2,
    "timeout": 120,
    "retry": 180,
    "queue_limit": 50,
    "bulk": 10,
    "orm": "default",  # koristi bazu kao brokera - bez Redisa
    "catch_up": False,  # propustene periodicne poslove ne nadoknaduje
}


# --- Sigurnost -------------------------------------------------------------

SECURE_SSL_REDIRECT = env("SECURE_SSL_REDIRECT")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    X_FRAME_OPTIONS = "DENY"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
