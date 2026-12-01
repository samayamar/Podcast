from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse

# Diese Pfade sind auch erreichbar, solange Pflichtschritte offen sind.
_FREIE_NAMEN = (
    "konten:anmelden",
    "konten:abmelden",
    "konten:passwort_aendern",
    "konten:zwei_faktor_pruefen",
    "konten:zwei_faktor_einrichten",
    "kern:gesundheit",
)


class KontoPflichtenMiddleware:
    """Erzwingt nach der Anmeldung, in dieser Reihenfolge:

    1. Bestätigung mit dem 2. Faktor, wenn ein TOTP-Gerät eingerichtet ist,
    2. Änderung des Erstpassworts,
    3. Einrichtung von TOTP für Vorgesetzte und Admins.

    Bis dahin ist keine andere Seite erreichbar.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self._frei = None

    def _freie_pfade(self):
        if self._frei is None:
            self._frei = {reverse(n) for n in _FREIE_NAMEN}
        return self._frei

    def __call__(self, request):
        ziel = self._pflichtschritt(request)
        if (
            ziel
            and request.path not in self._freie_pfade()
            and not request.path.startswith("/static/")
        ):
            if request.headers.get("HX-Request"):
                antwort = HttpResponse(status=204)
                antwort["HX-Redirect"] = reverse(ziel)
                return antwort
            return redirect(ziel)
        return self.get_response(request)

    @staticmethod
    def _pflichtschritt(request):
        user = request.user
        if not user.is_authenticated:
            return None
        hat_geraet = user.hat_2fa_geraet()
        if hat_geraet and not user.is_verified():
            return "konten:zwei_faktor_pruefen"
        if user.muss_passwort_aendern:
            return "konten:passwort_aendern"
        if user.braucht_2fa and not hat_geraet:
            return "konten:zwei_faktor_einrichten"
        return None
