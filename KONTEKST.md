# IKRE app – kontekst projekta

Stanje na dan 28.11.2026. Izvorni plan: https://claude.ai/artifact/YUtn5uyMwWDAZdjJp1UoaZ

## Cilj

Web aplikacija u Djangu, prilagođena mobitelu. U njoj admini najavljuju posjete gostiju, a vođe sekcija dobijaju samo zadatke svoje sekcije i potvrđuju jesu li ih obavili.

- Admin unosi posjetu (jednog ili više gostiju), bira potrebne sekcije i za svaku zadaje rok od–do.
- Svaki vođa dobija email i notifikaciju u aplikaciji, i to samo za svoju sekciju.
- Vođa odgovara **Obavljeno** ili **Nije obavljeno**, uz komentar.
- Aplikacija je samo na bosanskom jeziku.
- Izvoz posjeta u PDF ili Excel nije potreban.

## Uloge

| Uloga | Broj | Šta vidi | Šta može |
| --- | --- | --- | --- |
| Admin | do 5 | sve posjete svih admina | kreira, mijenja i otkazuje posjete; dodaje i uklanja sekcije s posjete; dodaje vođe i sekcije |
| Vođa sekcije | 20–30 | samo zadatke svojih sekcija | odgovara Obavljeno / Nije obavljeno + komentar; može promijeniti odgovor dok posjeta ne završi |

- Članovi sekcija nemaju račune.
- Svaka sekcija ima tačno jednog vođu, a jedna osoba može voditi više sekcija.
- Nema javne registracije: admin dodaje vođu (ime, email, sekcije), a vođa dobija email s linkom za postavljanje lozinke.
- Zaboravljena lozinka: standardni Django reset putem emaila.
- Admin može deaktivirati vođu i dodijeliti sekciju drugome. Stari zadaci ostaju u historiji.

## Model podataka

Tabele su: korisnik, sekcija, posjeta, gost, zadatak, historija_zadatka i notifikacija (vidi `schema.sql`).

- Svaka sekcija označena na posjeti postaje jedan **zadatak**, a vođa vidi samo svoje zadatke.
- Sekcije su zapisi u bazi, ne fiksni checkboxovi.
- Status zadatka: Na čekanju / U procesu / Obavljeno / Nije obavljeno / Otkazano.
- "Kasni" se ne čuva u bazi. Zadatak kasni ako je još Na čekanju ili U procesu, a rok_do je prošao.
- Historija bilježi svaki odgovor i svaku izmjenu (ko, kada, stari i novi status, komentar).

## Tok rada (odluke)

1. **Kreiranje**: admin spremi posjetu. Za svaku označenu sekciju nastaje zadatak, a vođa dobija email i notifikaciju.
2. **Odgovor**: vođa odgovori Obavljeno ili Nije obavljeno, s komentarom. Svi admini dobijaju obavijest.
3. **Promjena odgovora**: moguća u oba smjera, ali samo dok posjeta ne završi, odnosno do vremena odlaska. Poslije toga je odgovor zaključan.
4. **Izmjena posjete**: **svaka** izmjena (gosti, datumi, razlog, napomena ili rok) vraća pogođene zadatke na Na čekanju, uz oznaku "Izmijenjeno".
5. **Dodavanje sekcije** radi isto kao novo kreiranje, samo za tu sekciju.
6. **Uklanjanje sekcije ili otkazivanje posjete**: zadatak postaje Otkazano, a zapis ostaje u historiji.

## Notifikacije

Svaki događaj šalje email i notifikaciju u aplikaciji (zvonce s brojem nepročitanih).

| Događaj | Ko dobija |
| --- | --- |
| Nova posjeta / nova sekcija | vođa te sekcije |
| Izmjena posjete ili roka | vođe sekcija na toj posjeti |
| Sekcija uklonjena / posjeta otkazana | vođe pogođenih sekcija |
| Vođa odgovorio ili promijenio odgovor | svi admini |
| Podsjetnik **24h prije rok_od** (ako zadatak još čeka) | vođa |
| Prošao rok_do bez odgovora | vođa i svi admini |

- Emailovi idu u pozadini.
- Periodični posao provjerava podsjetnike i kašnjenja svakih 15 minuta.
- Svaki email ima direktan link na zadatak.

## Dashboard

- **Home** (svi): nadolazeće posjete (lista i kalendar), brojke (na čekanju, kasni, nije obavljeno) i zadnje notifikacije.
- **Moje obaveze** (vođa): kartice zadataka sa filterima, dugmad Obavljeno / Nije obavljeno s komentarom, "Promijeni odgovor" i oznaka "Izmijenjeno".
- **Historija** (vođa): sve završene posjete u kojima su učestvovale njegove sekcije, samo za čitanje.
- **Moji upiti** (admin): sve posjete sa filterom "samo moje" i statusi po sekcijama. Pretraga po gostu i datumu. Sve završene posjete trajno ostaju u historiji.
- **Administracija** (admin): upravljanje vođama i sekcijama.
- **Forma za novu posjetu**: jedna stranica s dijelovima za podatke o posjeti, goste ("+ Dodaj gosta") i sekcije. Kad se sekcija označi, otvore se polja za rok i napomenu.

## Tehnologije

| Dio | Izbor |
| --- | --- |
| Backend | Django 5 |
| Baza | PostgreSQL (SQLite za razvoj) |
| Izgled | Bootstrap 5, kartice, donja navigacija |
| Interakcija | HTMX |
| Pozadinski poslovi | django-q2 (ili Celery + Redis) |
| Email | Django SMTP; provajder se bira kasnije |
| Hosting | bira i postavlja **DevOps tim** |

- Opcionalno PWA (ikonica na ekranu, kasnije push).
- Datumi u formatu 03.12.2026. 08:00, vremenska zona Europe/Sarajevo.

## Faze razvoja

1. Osnova: modeli, login, uloge, dodavanje vođa
2. Posjete: forma, automatsko kreiranje zadataka
3. Dashboard: ekrani, filteri, pretraga
4. Odgovori: odgovor, promjena odgovora, historija
5. Izmjene i otkazivanje
6. Notifikacije: zvonce, emailovi, podsjetnici, kašnjenja
7. Završetak: mobilni dizajn, PWA, testiranje, predaja DevOps timu za hosting i deploy

## Stanje razvoja

- **Faza 1 – gotova**: modeli, prijava emailom, zaboravljena lozinka, uloge (`korisnici/dozvole.py`), Administracija (vođe i sekcije), pozivnica emailom s linkom za lozinku, deaktivacija vođe, prebacivanje otvorenih zadataka na novog vođu (`korisnici/servisi.py`).
- Svi emailovi idu kroz `ikre/emailovi.py` (django-q; `EMAIL_SINHRONO=True` šalje odmah, bez `qcluster`).
- Testovi: `.venv/Scripts/python -m pytest`
- **Faza 2 – gotova**: forma za novu posjetu (podaci, gosti, sekcije s rokom i napomenom), automatsko kreiranje zadataka (`posjete/servisi.py`), detalji posjete i zadatka, privremena lista posjeta i početna.
  - Pravila forme: barem jedan gost i jedna sekcija; odlazak poslije dolaska i u budućnosti; rok_do ≥ rok_od i ne poslije odlaska.
  - Sekcija bez vođe: forma upozori, zadatak se kreira bez vođe i preuzima ga vođa kad mu admin dodijeli sekciju.
- **Faza 4 – gotova** (urađena prije faze 3): vođa odgovara Obavljeno / U procesu / Nije obavljeno uz komentar (`posjete/servisi.odgovori`), mijenja odgovor u bilo kom smjeru dok posjeta ne završi; svaki odgovor ide u historiju.
  - Novi status **U procesu** (dodan 28.11.2026., nije bio u izvornom planu).
  - Komentar je obavezan samo za "Nije obavljeno".
- **Faza 3 – gotova**: početna (brojke, nadolazeće posjete kao lista i kalendar, zadnje obavijesti), Moje obaveze (filteri po statusu i sekciji, odgovor s kartice), Historija vođe, Upiti za admina (pretraga, stanje, status sekcija, period, samo moje, paginacija). Upiti su u `posjete/upiti.py`.
- **Faza 5 – gotova**: izmjena posjete (`posjete/servisi.izmijeni_posjetu`), dodavanje i uklanjanje sekcija, otkazivanje uz neobavezan razlog.
  - Izmjena podataka ili gostiju → svi aktivni zadaci na čekanje; izmjena roka ili napomene sekcije → samo taj zadatak. Stari odgovor i komentar ostaju samo u historiji.
  - Ponovo dodana sekcija vraća svoj ranije otkazani zadatak (jedan zadatak po sekciji na posjeti).
  - Otkazivanje se ne može poništiti. Završena posjeta se ne može ni mijenjati ni otkazati.
- **Faza 6 – gotova**: obavijesti (`notifikacije/servisi.py`) za sve događaje iz tabele iznad, plus obavijest novom vođi o preuzetim zadacima. Zvonce s brojem nepročitanih, stranica Obavijesti; otvaranje zadatka označava njegove obavijesti pročitanim.
  - Emailovi idu tek nakon uspješne transakcije (`on_commit`).
  - Periodični posao `notifikacije.zadaci.provjeri_rokove` svakih 15 min (raspored u migraciji, pokreće ga `qcluster`); ručno: `manage.py provjeri_rokove`.
  - Ako rok počinje za manje od 24h kad se zadatak napravi ili mu se promijeni rok, odvojen podsjetnik se ne šalje (obavijest o zadatku je dovoljna).
  - Kašnjenje se javlja i za "U procesu"; kašnjenja starija od 7 dana se ne javljaju.
- Sljedeće: faza 7 (mobilni dizajn, PWA, testiranje, predaja DevOps timu).

## Otvoreno

- Domena i email adresa za slanje obavijesti (odlučuje se kasnije).

## Fajlovi u projektu

- `schema.sql`: šema baze (PostgreSQL), provjerena na PostgreSQL 16
- `.env.example`: sve varijable okruženja
- `API_KLJUCEVI.md`: koji ključevi trebaju, ko ih pribavlja i kako
