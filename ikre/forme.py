"""Zajednicko za forme: Bootstrap 5 klase na svim poljima."""

from django import forms


class BootstrapMixin:
    """Dodaje Bootstrap klase widgetima, da sabloni ostanu jednostavni."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for polje in self.fields.values():
            w = polje.widget
            if isinstance(w, (forms.CheckboxSelectMultiple, forms.RadioSelect)):
                klasa = "form-check-input"
            elif isinstance(w, forms.CheckboxInput):
                klasa = "form-check-input"
            elif isinstance(w, forms.Select):
                klasa = "form-select"
            else:
                klasa = "form-control"
            w.attrs["class"] = f"{w.attrs.get('class', '')} {klasa}".strip()

    def full_clean(self):
        super().full_clean()
        # Crveni okvir na poljima s greskom.
        for ime in self.errors:
            if ime in self.fields:
                w = self.fields[ime].widget
                if "is-invalid" not in w.attrs.get("class", ""):
                    w.attrs["class"] += " is-invalid"
