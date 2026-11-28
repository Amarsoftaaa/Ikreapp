# IKRE app

Web aplikacija za najavu posjeta gostiju, prilagođena mobitelu. Admini najavljuju posjete i biraju sekcije koje trebaju nešto pripremiti (čišćenje, kolači, prevoz…). Vođa svake sekcije vidi samo svoje zadatke i javlja jesu li obavljeni.

Aplikacija je samo na bosanskom jeziku.

## Šta aplikacija radi

| Uloga | Šta može |
| --- | --- |
| **Admin** (do 5) | najavljuje posjete (gosti, datumi, sekcije s rokovima), vidi sve posjete i statuse, pretražuje ih, upravlja vođama i sekcijama |
| **Vođa sekcije** | vidi samo zadatke svojih sekcija, odgovara **Obavljeno / U procesu / Nije obavljeno** uz komentar, mijenja odgovor dok posjeta ne završi, vidi historiju |

- Za svaku sekciju označenu na posjeti nastaje jedan **zadatak**, koji dobija vođa te sekcije.
- Javne registracije nema. Admin dodaje vođu, a vođa dobija email s linkom za postavljanje lozinke.
- Svaki odgovor i svaka promjena bilježe se u historiji zadatka.

Detaljan plan i sve poslovne odluke su u [KONTEKST.md](KONTEKST.md).

## Tehnologije

| Dio | Izbor |
| --- | --- |
| Backend | Python 3.12+ (razvijano na 3.13), Django 5.2 LTS |
| Baza | PostgreSQL u produkciji; SQLite za lokalni razvoj |
| Izgled | Django šabloni, Bootstrap 5, HTMX (oba s CDN-a jsdelivr) |
| Pozadinski poslovi | django-q2, s bazom kao brokerom (Redis nije potreban) |
| Statika | WhiteNoise (nginx za statiku nije potreban) |
| Testovi | pytest + pytest-django |

## Lokalno pokretanje

Potrebni su Python 3.12+ i git.

```bash
git clone https://github.com/Amarsoftaaa/Ikreapp.git
cd Ikreapp

python -m venv .venv
# Windows (Git Bash):  source .venv/Scripts/activate
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# Linux / macOS:        source .venv/bin/activate

python -m pip install -r requirements.txt

cp .env.example .env          # zadane vrijednosti su dovoljne za razvoj
python manage.py migrate      # pravi bazu i početne sekcije
python manage.py createsuperuser
python manage.py runserver
```

Aplikacija je na http://127.0.0.1:8000/. Prijava je emailom.

U razvoju se emailovi (pozivnica, nova lozinka, obavijesti o zadacima) ne šalju, nego se ispisuju u terminal u kojem radi `runserver`. Odatle se kopira npr. link za postavljanje lozinke.

Podsjetnike i obavijesti o kašnjenju u produkciji šalje `qcluster` svakih 15 minuta. Lokalno se provjera pokreće ručno: `python manage.py provjeri_rokove`.

## Testovi

```bash
python -m pytest
```

Testovi koriste privremenu bazu i ne diraju `db.sqlite3`.

## Varijable okruženja

Sve se čita iz fajla `.env` (predložak je [.env.example](.env.example)). `.env` se nikad ne commita.

| Varijabla | Razvoj | Produkcija |
| --- | --- | --- |
| `SECRET_KEY` | bilo šta | **obavezno** novi, tajni ključ |
| `DEBUG` | `True` | **`False`** |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | domena aplikacije |
| `BASE_URL` | `http://127.0.0.1:8000` | puna adresa, npr. `https://ikre.example.ba`; koristi se za linkove u emailovima |
| `DATABASE_URL` | prazno → SQLite | `postgres://korisnik:lozinka@host:5432/baza` |
| `EMAIL_BACKEND` | console (ispis u terminal) | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | – | podaci SMTP provajdera |
| `DEFAULT_FROM_EMAIL` | – | adresa pošiljaoca obavijesti |
| `EMAIL_SINHRONO` | `True` (email se šalje odmah) | **`False`**; emailove šalje `qcluster` |
| `SECURE_SSL_REDIRECT` | `False` | `True` kad radi HTTPS |
| `CSRF_TRUSTED_ORIGINS` | – | npr. `https://ikre.example.ba` |

Novi `SECRET_KEY` se generiše ovako:

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

## Produkcija (za DevOps)

Aplikacija u produkciji traži **dva procesa** nad istim kodom i istim `.env`:

1. **Web**, npr. `gunicorn ikre.wsgi` ili drugi WSGI server. Gunicorn još nije u `requirements.txt`, pa ga dodajte prema izabranom serveru.
2. **Pozadinski poslovi:** `python manage.py qcluster`. Bez njega se emailovi ne šalju, jer kad je `EMAIL_SINHRONO=False` čekaju u redu u bazi. Isti proces svakih 15 minuta pokreće provjeru rokova (podsjetnici 24h prije roka i obavijesti o kašnjenju). Raspored pravi migracija, pa ga ne treba posebno postavljati.

Pri svakom deployu:

```bash
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy
```

Napomene:

- Kad je `DEBUG=False`, uključeni su sigurni kolačići, HSTS i `X-Frame-Options: DENY`. Aplikacija očekuje da je iza proxyja koji šalje `X-Forwarded-Proto`.
- Prvog admina pravi `python manage.py createsuperuser`. Ostale vođe dodaju admini kroz aplikaciju.
- Django admin je na `/django-admin/` i služi samo za tehničko održavanje. Svakodnevni rad ide kroz aplikaciju.
- Vremenska zona je `Europe/Sarajevo`, a datumi se prikazuju kao `03.12.2026. 08:00`.

## Struktura projekta

```
ikre/           postavke, glavni URL-ovi, početna, slanje emailova (emailovi.py)
korisnici/      korisnici, sekcije, prijava, uloge, Administracija (vođe i sekcije)
posjete/        posjete, gosti, zadaci, historija; forme, odgovori, dashboard upiti
notifikacije/   model obavijesti u aplikaciji (zvonce)
templates/      zajednički šabloni (osnova stranice, greške, početna)
static/         CSS i JavaScript
```

Poslovna pravila su u `servisi.py` fajlovima svake aplikacije, a view-ovi samo čitaju forme i pozivaju te funkcije.

## Stanje razvoja

| Faza | Šta | Stanje |
| --- | --- | --- |
| 1 | Osnova: modeli, prijava, uloge, vođe i sekcije | ✅ |
| 2 | Najava posjete, automatsko kreiranje zadataka | ✅ |
| 3 | Početna, Moje obaveze, Historija, Upiti | ✅ |
| 4 | Odgovori vođa i promjena odgovora | ✅ |
| 5 | Izmjena i otkazivanje posjete, dodavanje i uklanjanje sekcija | ✅ |
| 6 | Obavijesti: zvonce, emailovi, podsjetnici, kašnjenja | ✅ |
| 7 | Završetak: mobilni dizajn, PWA, testiranje, predaja za hosting | ⏳ |
