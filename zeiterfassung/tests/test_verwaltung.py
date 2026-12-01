import pytest
from django.urls import reverse
from django_otp.plugins.otp_totp.models import TOTPDevice

from conftest import TEST_PASSWORT
from konten.models import Benutzer
from protokoll.models import Eintrag

pytestmark = pytest.mark.django_db

VERWALTUNG_GET = [
    "verwaltung:kennungen",
    "verwaltung:kennung_anlegen",
    "verwaltung:einstellungen",
    "verwaltung:protokoll",
]
VERWALTUNG_POST = [
    "verwaltung:passwort_zuruecksetzen",
    "verwaltung:zwei_faktor_zuruecksetzen",
    "verwaltung:aktiv_umschalten",
]


@pytest.mark.parametrize("name", VERWALTUNG_GET)
@pytest.mark.parametrize("rolle", ["ma1", "vorgesetzt"])
def test_verwaltung_nur_fuer_admins(client, team, anmelden, name, rolle):
    anmelden(team[rolle])
    assert client.get(reverse(name)).status_code == 403


@pytest.mark.parametrize("name", VERWALTUNG_POST)
def test_verwaltungsaktionen_nur_fuer_admins(client, team, anmelden, name):
    anmelden(team["vorgesetzt"])
    r = client.post(reverse(name, args=[team["ma1"].pk]))
    assert r.status_code == 403
    assert (
        client.get(reverse("verwaltung:kennung_bearbeiten", args=[team["ma1"].pk])).status_code
        == 403
    )


@pytest.mark.parametrize("name", VERWALTUNG_GET)
def test_verwaltung_ohne_anmeldung_leitet_um(client, db, name):
    r = client.get(reverse(name))
    assert r.status_code == 302 and reverse("konten:anmelden") in r.url


@pytest.mark.parametrize("name", VERWALTUNG_GET)
def test_admin_hat_zugriff(client, team, anmelden, name):
    anmelden(team["admin"])
    assert client.get(reverse(name)).status_code == 200


def test_kennung_anlegen_zeigt_erstpasswort_einmalig(client, team, anmelden):
    anmelden(team["admin"])
    r = client.post(
        reverse("verwaltung:kennung_anlegen"),
        {
            "kennung": "ma-95",
            "ist_mitarbeitend": "on",
            "vorgesetzt": team["vorgesetzt"].pk,
        },
    )
    assert r.status_code == 200
    neu = Benutzer.objects.get(kennung="MA-95")
    assert neu.muss_passwort_aendern
    passwort = r.context["passwort"]
    assert neu.check_password(passwort)
    assert Eintrag.objects.filter(betroffen=neu, aktion="Kennung angelegt").exists()


def test_mitarbeitende_brauchen_vorgesetzte(client, team, anmelden):
    anmelden(team["admin"])
    r = client.post(
        reverse("verwaltung:kennung_anlegen"), {"kennung": "MA-95", "ist_mitarbeitend": "on"}
    )
    assert r.status_code == 200
    assert not Benutzer.objects.filter(kennung="MA-95").exists()


def test_ungueltiges_kennungsformat(client, team, anmelden):
    anmelden(team["admin"])
    client.post(reverse("verwaltung:kennung_anlegen"), {"kennung": "Max Muster", "ist_admin": "on"})
    assert not Benutzer.objects.filter(kennung__icontains="max").exists()


def test_passwort_zuruecksetzen(client, team, anmelden):
    anmelden(team["admin"])
    ma = team["ma1"]
    r = client.post(reverse("verwaltung:passwort_zuruecksetzen", args=[ma.pk]))
    ma.refresh_from_db()
    assert ma.muss_passwort_aendern
    assert ma.check_password(r.context["passwort"])
    assert not ma.check_password(TEST_PASSWORT)
    assert Eintrag.objects.filter(betroffen=ma, aktion="Passwort zurückgesetzt").exists()


def test_passwort_zuruecksetzen_beendet_sitzungen(client, team, anmelden, django_user_model):
    from django.test import Client

    ma_client = Client()
    ma_client.force_login(team["ma1"])
    assert ma_client.get(reverse("kern:start")).status_code == 200
    anmelden(team["admin"])
    client.post(reverse("verwaltung:passwort_zuruecksetzen", args=[team["ma1"].pk]))
    assert ma_client.get(reverse("kern:start")).status_code == 302


def test_2fa_zuruecksetzen(client, team, anmelden):
    TOTPDevice.objects.create(user=team["vorgesetzt"], name="t", confirmed=True)
    anmelden(team["admin"])
    client.post(reverse("verwaltung:zwei_faktor_zuruecksetzen", args=[team["vorgesetzt"].pk]))
    assert not TOTPDevice.objects.filter(user=team["vorgesetzt"]).exists()


def test_letzter_admin_kann_nicht_deaktiviert_werden(client, team, anmelden):
    anmelden(team["admin"])
    client.post(reverse("verwaltung:aktiv_umschalten", args=[team["admin"].pk]))
    team["admin"].refresh_from_db()
    assert team["admin"].is_active


def test_letzter_admin_kann_sich_adminrolle_nicht_nehmen(client, team, anmelden):
    anmelden(team["admin"])
    client.post(
        reverse("verwaltung:kennung_bearbeiten", args=[team["admin"].pk]),
        {"kennung": "MA-99", "ist_vorgesetzt": "on"},
    )
    team["admin"].refresh_from_db()
    assert team["admin"].ist_admin


def test_deaktivieren_und_protokoll(client, team, anmelden):
    anmelden(team["admin"])
    client.post(reverse("verwaltung:aktiv_umschalten", args=[team["ma1"].pk]))
    team["ma1"].refresh_from_db()
    assert not team["ma1"].is_active and team["ma1"].deaktiviert_am
    assert Eintrag.objects.filter(aktion="Kennung deaktiviert").exists()


def test_einstellungen_aenderung_wird_protokolliert(client, team, anmelden):
    from kern.models import Einstellungen

    anmelden(team["admin"])
    daten = {
        "bundesland": "NW",
        "aufbewahrung_monate": 24,
        "urlaub_standard_tage": "28",
        "urlaub_verfall_monat": 3,
        "urlaub_verfall_tag": 31,
        "urlaub_uebertrag_max": "",
        "halbe_urlaubstage": "on",
        "heiligabend": "frei",
        "silvester": "halb",
    }
    r = client.post(reverse("verwaltung:einstellungen"), daten)
    assert r.status_code == 302
    assert Einstellungen.laden().bundesland == "NW"
    eintrag = Eintrag.objects.get(aktion="Einstellungen geändert")
    assert eintrag.vorher["bundesland"] == "BY" and eintrag.nachher["bundesland"] == "NW"


def test_aufbewahrung_mindestens_24_monate(client, team, anmelden):
    anmelden(team["admin"])
    r = client.post(
        reverse("verwaltung:einstellungen"),
        {
            "bundesland": "BY",
            "aufbewahrung_monate": 6,
            "urlaub_standard_tage": "30",
            "urlaub_verfall_monat": 3,
            "urlaub_verfall_tag": 31,
            "heiligabend": "halb",
            "silvester": "halb",
        },
    )
    assert r.status_code == 200
    assert "aufbewahrung_monate" in r.context["form"].errors
