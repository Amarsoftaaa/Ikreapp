from django import forms
from django.db.models import Q
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)

from ikre.emailovi import posalji_email
from ikre.forme import BootstrapMixin

from .models import Korisnik, Sekcija


class PrijavaForm(BootstrapMixin, AuthenticationForm):
    """Prijava emailom; velika i mala slova u adresi nisu bitna."""

    username = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )

    error_messages = {
        "invalid_login": "Pogrešan email ili lozinka.",
        "inactive": "Ovaj račun je deaktiviran. Obratite se administratoru.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class ZaboravljenaLozinkaForm(BootstrapMixin, PasswordResetForm):
    """
    Standardni Django reset, uz dvije razlike:
    - radi i za pozvanog vođu koji još nije postavio lozinku (služi kao nova pozivnica),
    - email ide kroz pozadinski red kao i svi ostali.
    """

    email = forms.EmailField(
        label="Email", max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email"})
    )

    def get_users(self, email):
        return Korisnik.objects.filter(email__iexact=email.strip(), is_active=True)

    def send_mail(
        self,
        subject_template_name,
        email_template_name,
        context,
        from_email,
        to_email,
        html_email_template_name=None,
    ):
        from .servisi import link_za_lozinku

        korisnik = context["user"]
        posalji_email(
            [to_email],
            "korisnici/email/reset_lozinke",
            {"korisnik": korisnik, "link": link_za_lozinku(korisnik)},
        )


class PostaviLozinkuForm(BootstrapMixin, SetPasswordForm):
    pass


class PromjenaLozinkeForm(BootstrapMixin, PasswordChangeForm):
    pass


class SekcijeField(forms.ModelMultipleChoiceField):
    """Checkboxovi sekcija, uz ime trenutnog vođe pored naziva."""

    widget = forms.CheckboxSelectMultiple

    def label_from_instance(self, sekcija):
        if sekcija.vodja_id:
            return f"{sekcija.naziv} (sada: {sekcija.vodja})"
        return sekcija.naziv


class VodjaForm(BootstrapMixin, forms.ModelForm):
    sekcije = SekcijeField(
        label="Sekcije koje vodi",
        queryset=Sekcija.objects.none(),
        required=False,
        help_text="Ako sekcija već ima vođu, prelazi na ovu osobu.",
    )

    class Meta:
        model = Korisnik
        fields = ["ime_i_prezime", "email", "telefon"]
        widgets = {
            "email": forms.EmailInput(attrs={"autocomplete": "off"}),
            "telefon": forms.TextInput(attrs={"inputmode": "tel"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        uslov = Q(aktivna=True)
        if self.instance.pk:
            # Neaktivne sekcije koje osoba već vodi i dalje se prikazuju.
            uslov |= Q(vodja=self.instance)
            self.fields["sekcije"].initial = list(self.instance.sekcije.all())
        self.fields["sekcije"].queryset = (
            Sekcija.objects.select_related("vodja").filter(uslov).order_by("naziv")
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        postoji = Korisnik.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if postoji.exists():
            raise forms.ValidationError("Korisnik s ovom email adresom već postoji.")
        return email


class SekcijaForm(BootstrapMixin, forms.ModelForm):
    # Nije polje modela namjerno: promjena vođe ide kroz `servisi.dodijeli_vodju`,
    # koji prebacuje i otvorene zadatke.
    vodja = forms.ModelChoiceField(
        label="Vođa",
        queryset=Korisnik.objects.none(),
        required=False,
        empty_label="— bez vođe —",
    )

    class Meta:
        model = Sekcija
        fields = ["naziv", "opis", "aktivna"]
        widgets = {"opis": forms.Textarea(attrs={"rows": 3})}

    field_order = ["naziv", "vodja", "opis", "aktivna"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vodja"].queryset = Korisnik.objects.filter(
            uloga=Korisnik.Uloga.VODJA, is_active=True
        )
        self.fields["vodja"].initial = self.instance.vodja_id

    def clean_naziv(self):
        naziv = " ".join(self.cleaned_data["naziv"].split())
        postoji = Sekcija.objects.filter(naziv__iexact=naziv).exclude(pk=self.instance.pk)
        if postoji.exists():
            raise forms.ValidationError("Sekcija s ovim nazivom već postoji.")
        return naziv
