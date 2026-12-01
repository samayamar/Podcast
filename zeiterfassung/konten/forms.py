from django import forms
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm

from kern.models import Einstellungen

from .models import Benutzer


class AnmeldeForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Kennung oder Passwort ist falsch.",
        "inactive": "Diese Kennung ist deaktiviert.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Kennung"
        self.fields["username"].widget.attrs.update(
            {"autocapitalize": "characters", "autocomplete": "username", "placeholder": "MA-01"}
        )

    def clean_username(self):
        return (self.cleaned_data.get("username") or "").upper().strip()


class NeuesPasswortForm(SetPasswordForm):
    """Passwort ändern. Beim Erstpasswort muss das alte nicht eingegeben werden,
    weil der Admin es gerade ausgegeben hat und die Sitzung schon angemeldet ist."""


class TokenForm(forms.Form):
    token = forms.CharField(
        label="6-stelliger Code aus der Authenticator-App",
        max_length=6,
        min_length=6,
        widget=forms.TextInput(
            attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "pattern": "[0-9]*"}
        ),
    )

    def clean_token(self):
        token = self.cleaned_data["token"].strip()
        if not token.isdigit():
            raise forms.ValidationError("Bitte nur Ziffern eingeben.")
        return token


class BenutzerForm(forms.ModelForm):
    class Meta:
        model = Benutzer
        fields = [
            "kennung",
            "ist_mitarbeitend",
            "ist_vorgesetzt",
            "ist_admin",
            "vorgesetzt",
            "eintritt",
            "austritt",
        ]
        widgets = {
            "eintritt": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "austritt": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Benutzer.objects.filter(ist_vorgesetzt=True, is_active=True)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        self.fields["vorgesetzt"].queryset = qs

    def clean_kennung(self):
        return (self.cleaned_data.get("kennung") or "").upper().strip()

    def clean(self):
        daten = super().clean()
        if not any(daten.get(f) for f in ("ist_mitarbeitend", "ist_vorgesetzt", "ist_admin")):
            raise forms.ValidationError("Bitte mindestens eine Rolle auswählen.")
        if daten.get("ist_mitarbeitend") and not daten.get("vorgesetzt"):
            self.add_error(
                "vorgesetzt", "Mitarbeitende brauchen eine/n Vorgesetzte/n für Genehmigungen."
            )
        ein, aus = daten.get("eintritt"), daten.get("austritt")
        if ein and aus and aus < ein:
            self.add_error("austritt", "Austritt liegt vor dem Eintritt.")
        return daten


class EinstellungenForm(forms.ModelForm):
    class Meta:
        model = Einstellungen
        fields = [
            "bundesland",
            "aufbewahrung_monate",
            "urlaub_standard_tage",
            "urlaub_verfall_monat",
            "urlaub_verfall_tag",
            "urlaub_uebertrag_max",
            "halbe_urlaubstage",
            "heiligabend",
            "silvester",
        ]
