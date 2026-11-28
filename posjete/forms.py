from django import forms
from django.forms import formset_factory
from django.forms.utils import ErrorDict
from django.utils import timezone

from ikre.forme import BootstrapMixin

from .models import Posjeta, Zadatak

# <input type="datetime-local"> salje i ocekuje ovaj format.
DATUM_VRIJEME = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")


class PosjetaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Posjeta
        fields = ["razlog", "lokacija", "datum_dolaska", "datum_odlaska", "napomena"]
        widgets = {
            "razlog": forms.Textarea(attrs={"rows": 2}),
            "napomena": forms.Textarea(attrs={"rows": 2}),
            "datum_dolaska": DATUM_VRIJEME,
            "datum_odlaska": DATUM_VRIJEME,
        }

    def clean(self):
        podaci = super().clean()
        dolazak, odlazak = podaci.get("datum_dolaska"), podaci.get("datum_odlaska")
        if dolazak and odlazak and odlazak <= dolazak:
            self.add_error("datum_odlaska", "Odlazak mora biti poslije dolaska.")
        if odlazak and odlazak <= timezone.now():
            self.add_error("datum_odlaska", "Vrijeme odlaska je već prošlo.")
        return podaci


class GostForm(BootstrapMixin, forms.Form):
    ime_i_prezime = forms.CharField(label="Ime i prezime", max_length=150)
    institucija = forms.CharField(label="Institucija", max_length=200, required=False)
    funkcija = forms.CharField(label="Funkcija", max_length=200, required=False)


class BaseGostiFormSet(forms.BaseFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        gosti = [f for f in self.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]
        if not gosti:
            raise forms.ValidationError("Dodajte barem jednog gosta.")

    @property
    def gosti(self):
        """Popunjeni gosti, bez obrisanih i praznih redova."""
        return [
            f.cleaned_data
            for f in self.forms
            if f.cleaned_data and not f.cleaned_data.get("DELETE")
        ]


GostiFormSet = formset_factory(
    GostForm, formset=BaseGostiFormSet, extra=0, min_num=1, can_delete=True
)


class SekcijaNaPosjetiForm(BootstrapMixin, forms.Form):
    """
    Jedna sekcija u formi posjete: da li je potrebna, rok od-do i napomena.
    Prefiks je `sekcija-<pk>`, pa se sve sekcije salju u istoj formi.
    """

    ukljucena = forms.BooleanField(required=False)
    rok_od = forms.DateTimeField(label="Rok od", required=False, widget=DATUM_VRIJEME)
    rok_do = forms.DateTimeField(label="Rok do", required=False, widget=DATUM_VRIJEME)
    napomena = forms.CharField(
        label="Napomena za sekciju",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, sekcija, zadatak=None, **kwargs):
        self.sekcija = sekcija
        self.zadatak = zadatak  # postojeći zadatak kod izmjene posjete
        kwargs.setdefault("prefix", f"sekcija-{sekcija.pk}")
        if zadatak is not None and zadatak.status != Zadatak.Status.OTKAZANO:
            kwargs.setdefault(
                "initial",
                {
                    "ukljucena": True,
                    "rok_od": zadatak.rok_od,
                    "rok_do": zadatak.rok_do,
                    "napomena": zadatak.napomena_za_sekciju,
                },
            )
        super().__init__(*args, **kwargs)
        self.fields["ukljucena"].label = sekcija.naziv
        self.fields["ukljucena"].widget.attrs["data-sekcija-prekidac"] = ""

    def full_clean(self):
        super().full_clean()
        # Polja neoznačene sekcije se ignorišu, čak i ako u njima ostane neispravan unos.
        if self.is_bound and not self.cleaned_data.get("ukljucena"):
            self._errors = ErrorDict()

    def clean(self):
        podaci = super().clean()
        if not podaci.get("ukljucena"):
            return podaci
        od, do = podaci.get("rok_od"), podaci.get("rok_do")
        if not od:
            self.add_error("rok_od", "Upišite od kada sekcija može početi.")
        if not do:
            self.add_error("rok_do", "Upišite do kada sekcija mora završiti.")
        if od and do and do < od:
            self.add_error("rok_do", "Rok do ne može biti prije roka od.")
        return podaci


def sekcije_forme(sekcije, data=None, zadaci=None):
    """Po jedna forma za svaku sekciju; `zadaci` je {sekcija_id: Zadatak} kod izmjene."""
    zadaci = zadaci or {}
    return [SekcijaNaPosjetiForm(data, sekcija=s, zadatak=zadaci.get(s.pk)) for s in sekcije]


def provjeri_sekcije(forme, posjeta_form):
    """
    Provjere koje vežu sekcije uz posjetu. Vraća listu izabranih (sekcija, podaci)
    ili None ako ima grešaka; greške se dodaju na same forme.
    """
    sve_ispravne = all(f.is_valid() for f in forme)
    izabrane = [f for f in forme if f.is_valid() and f.cleaned_data.get("ukljucena")]
    if not izabrane:
        posjeta_form.add_error(None, "Označite barem jednu sekciju.")
        return None

    odlazak = posjeta_form.cleaned_data.get("datum_odlaska") if posjeta_form.is_valid() else None
    for f in izabrane:
        rok_do = f.cleaned_data.get("rok_do")
        if odlazak and rok_do and rok_do > odlazak:
            f.add_error("rok_do", "Rok ne može biti poslije odlaska gostiju.")
            sve_ispravne = False

    if not sve_ispravne:
        return None
    return [(f.sekcija, f.cleaned_data) for f in izabrane]


class OdgovorForm(forms.Form):
    """Odgovor vođe. Status dolazi s dugmeta koje je kliknuto."""

    status = forms.ChoiceField(
        choices=[(s.value, s.label) for s in Zadatak.ODGOVORI],
        error_messages={"required": "Izaberite odgovor."},
    )
    komentar = forms.CharField(
        label="Komentar",
        required=False,
        max_length=2000,
        widget=forms.Textarea(
            attrs={"rows": 3, "class": "form-control", "placeholder": "Npr. šta je urađeno ili šta nedostaje"}
        ),
    )

    def clean(self):
        podaci = super().clean()
        if podaci.get("status") == Zadatak.Status.NIJE_OBAVLJENO and not podaci.get(
            "komentar", ""
        ).strip():
            self.add_error("komentar", "Napišite zašto zadatak nije obavljen.")
        return podaci


class UpitiForm(BootstrapMixin, forms.Form):
    """Filteri na stranici Upiti (admin). Sva polja su neobavezna."""

    q = forms.CharField(
        label="Pretraga",
        required=False,
        widget=forms.SearchInput(attrs={"placeholder": "Gost, institucija, razlog…"}),
    )
    od = forms.DateField(label="Od", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    do = forms.DateField(label="Do", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    stanje = forms.ChoiceField(label="Posjete", required=False)
    status = forms.ChoiceField(label="Status sekcija", required=False)
    samo_moje = forms.BooleanField(label="Samo moje", required=False)

    def __init__(self, *args, **kwargs):
        from .upiti import STANJA_POSJETE, STATUSI_U_POSJETI

        super().__init__(*args, **kwargs)
        self.fields["stanje"].choices = list(STANJA_POSJETE.items())
        self.fields["status"].choices = list(STATUSI_U_POSJETI.items())

    def clean(self):
        podaci = super().clean()
        if podaci.get("od") and podaci.get("do") and podaci["do"] < podaci["od"]:
            self.add_error("do", "Datum „do“ je prije datuma „od“.")
        return podaci
