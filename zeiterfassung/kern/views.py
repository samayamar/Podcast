from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render


@login_required
def start(request):
    return render(request, "kern/start.html")


def gesundheit(request):
    """Für den Container-Healthcheck. Gibt keine Daten preis."""
    return HttpResponse("ok", content_type="text/plain")
