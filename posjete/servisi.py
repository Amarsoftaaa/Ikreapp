"""Poslovna logika posjeta i zadataka."""

from django.db import transaction

from .models import Gost, HistorijaZadatka, Posjeta, Zadatak


@transaction.atomic
def kreiraj_posjetu(kreirao, podaci, gosti, sekcije):
    """
    Sprema posjetu, goste i po jedan zadatak za svaku izabranu sekciju.

    - `podaci`: polja posjete (razlog, lokacija, datumi, napomena)
    - `gosti`: lista dict-ova (ime_i_prezime, institucija, funkcija)
    - `sekcije`: lista parova (sekcija, {"rok_od", "rok_do", "napomena"})

    Zadatak dobija trenutnog vođu sekcije. Ako sekcija nema aktivnog vođu,
    zadatak čeka bez vođe dok ga admin ne dodijeli (tada ga vođa preuzima).
    """
    posjeta = Posjeta.objects.create(kreirao=kreirao, **podaci)

    Gost.objects.bulk_create(
        Gost(
            posjeta=posjeta,
            ime_i_prezime=g["ime_i_prezime"],
            institucija=g.get("institucija", ""),
            funkcija=g.get("funkcija", ""),
        )
        for g in gosti
    )

    zadaci = []
    for sekcija, s in sekcije:
        zadatak = Zadatak.objects.create(
            posjeta=posjeta,
            sekcija=sekcija,
            vodja=sekcija.vodja if sekcija.ima_vodju else None,
            rok_od=s["rok_od"],
            rok_do=s["rok_do"],
            napomena_za_sekciju=s.get("napomena", ""),
        )
        HistorijaZadatka.objects.create(
            zadatak=zadatak,
            korisnik=kreirao,
            akcija=HistorijaZadatka.Akcija.KREIRAN,
            novi_status=zadatak.status,
        )
        zadaci.append(zadatak)

    # TODO (faza 6): email i notifikacija vođi svakog zadatka.
    return posjeta
