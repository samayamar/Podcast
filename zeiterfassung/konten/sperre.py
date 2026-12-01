"""Hilfsfunktion für django-axes (Brute-Force-Schutz)."""


def axes_kennung(request, credentials):
    """Kennung normalisieren, damit 'ma-01' und 'MA-01' gemeinsam zählen."""
    wert = (credentials or {}).get("username") or request.POST.get("username", "")
    return wert.upper().strip()
