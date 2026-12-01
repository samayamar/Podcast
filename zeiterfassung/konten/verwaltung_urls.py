from django.urls import path

from . import verwaltung as v

app_name = "verwaltung"
urlpatterns = [
    path("kennungen/", v.kennungen, name="kennungen"),
    path("kennungen/neu/", v.kennung_anlegen, name="kennung_anlegen"),
    path("kennungen/<int:pk>/", v.kennung_bearbeiten, name="kennung_bearbeiten"),
    path("kennungen/<int:pk>/passwort/", v.passwort_zuruecksetzen, name="passwort_zuruecksetzen"),
    path(
        "kennungen/<int:pk>/zwei-faktor/",
        v.zwei_faktor_zuruecksetzen,
        name="zwei_faktor_zuruecksetzen",
    ),
    path("kennungen/<int:pk>/aktiv/", v.aktiv_umschalten, name="aktiv_umschalten"),
    path("einstellungen/", v.einstellungen, name="einstellungen"),
    path("protokoll/", v.protokoll, name="protokoll"),
]
