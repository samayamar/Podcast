"""Gemeinsame Test-Fixtures. Ausschließlich erfundene Testdaten (Kennungen MA-9x)."""

import pytest
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice

from konten.models import Benutzer

TEST_PASSWORT = "Test-Passwort-123!"


@pytest.fixture
def kennung_anlegen(db):
    def _anlegen(kennung, *, passwort=TEST_PASSWORT, muss_aendern=False, **rollen):
        rollen.setdefault("ist_mitarbeitend", True)
        user = Benutzer.objects.create_user(kennung, passwort, **rollen)
        user.muss_passwort_aendern = muss_aendern
        user.save()
        return user

    return _anlegen


def _mit_2fa(client, user):
    geraet, _ = TOTPDevice.objects.get_or_create(
        user=user, confirmed=True, defaults={"name": "Test"}
    )
    client.force_login(user)
    session = client.session
    session[DEVICE_ID_SESSION_KEY] = geraet.persistent_id
    session.save()
    return client


@pytest.fixture
def anmelden(client):
    """Meldet eine Kennung an – bei Bedarf inkl. bestätigtem 2. Faktor."""

    def _anmelden(user, c=None):
        c = c or client
        if user.braucht_2fa:
            return _mit_2fa(c, user)
        c.force_login(user)
        return c

    return _anmelden


@pytest.fixture
def team(kennung_anlegen):
    """Kleines erfundenes Team: Vorgesetzte MA-90, Mitarbeitende MA-91 und MA-92,
    reine Admin-Kennung MA-99 und MA-93 mit anderer Vorgesetzter (MA-94)."""
    chef = kennung_anlegen("MA-90", ist_vorgesetzt=True)
    andere_chefin = kennung_anlegen("MA-94", ist_vorgesetzt=True)
    return {
        "vorgesetzt": chef,
        "ma1": kennung_anlegen("MA-91", vorgesetzt=chef),
        "ma2": kennung_anlegen("MA-92", vorgesetzt=chef),
        "fremd": kennung_anlegen("MA-93", vorgesetzt=andere_chefin),
        "andere_vorgesetzte": andere_chefin,
        "admin": kennung_anlegen("MA-99", ist_admin=True, ist_mitarbeitend=False),
    }
