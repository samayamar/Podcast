import pytest
from django.urls import reverse
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice

from conftest import TEST_PASSWORT
from konten.models import Benutzer, erzeuge_erstpasswort

pytestmark = pytest.mark.django_db
ANMELDEN = reverse("konten:anmelden")


def _token(geraet):
    totp = TOTP(geraet.bin_key, geraet.step, geraet.t0, geraet.digits, geraet.drift)
    return f"{totp.token():06d}"


def test_benutzermodell_hat_keine_personenbezogenen_felder():
    felder = {f.name for f in Benutzer._meta.get_fields()}
    verboten = {
        "first_name",
        "last_name",
        "name",
        "email",
        "telefon",
        "phone",
        "geburtsdatum",
        "adresse",
        "address",
        "birthday",
    }
    assert not felder & verboten


def test_passwort_wird_mit_argon2_gespeichert(kennung_anlegen):
    user = kennung_anlegen("MA-91")
    assert user.password.startswith("argon2")


def test_erstpasswort_ist_zufaellig_und_lang_genug():
    pw = {erzeuge_erstpasswort() for _ in range(50)}
    assert len(pw) == 50
    assert all(len(p) == 14 for p in pw)


def test_naechste_kennung(kennung_anlegen):
    assert Benutzer.objects.naechste_kennung() == "MA-01"
    kennung_anlegen("MA-07")
    assert Benutzer.objects.naechste_kennung() == "MA-08"


def test_anmeldung_klein_geschriebene_kennung(client, kennung_anlegen):
    kennung_anlegen("MA-91")
    r = client.post(ANMELDEN, {"username": "ma-91", "password": TEST_PASSWORT})
    assert r.status_code == 302
    assert client.get(reverse("kern:start")).status_code == 200


def test_falsches_passwort(client, kennung_anlegen):
    kennung_anlegen("MA-91")
    r = client.post(ANMELDEN, {"username": "MA-91", "password": "falsch"})
    assert r.status_code == 200
    assert "Kennung oder Passwort ist falsch" in r.content.decode()


def test_brute_force_sperre_nach_5_fehlversuchen(client, kennung_anlegen):
    kennung_anlegen("MA-91")
    for _ in range(5):
        client.post(ANMELDEN, {"username": "MA-91", "password": "falsch"})
    r = client.post(ANMELDEN, {"username": "MA-91", "password": TEST_PASSWORT})
    assert r.status_code == 429
    assert "Vorübergehend gesperrt" in r.content.decode()


def test_sperre_gilt_auch_bei_anderer_schreibweise(client, kennung_anlegen):
    kennung_anlegen("MA-91")
    for kennung in ["MA-91", "ma-91", "Ma-91", " MA-91", "ma-91 "]:
        client.post(ANMELDEN, {"username": kennung, "password": "falsch"})
    r = client.post(ANMELDEN, {"username": "MA-91", "password": TEST_PASSWORT})
    assert r.status_code == 429


def test_axes_speichert_nur_gekuerzte_ip(client, kennung_anlegen):
    from axes.models import AccessAttempt

    kennung_anlegen("MA-91")
    client.post(ANMELDEN, {"username": "MA-91", "password": "falsch"}, REMOTE_ADDR="198.51.100.77")
    assert AccessAttempt.objects.get().ip_address == "198.51.100.0"


def test_deaktivierte_kennung_kann_sich_nicht_anmelden(client, kennung_anlegen):
    user = kennung_anlegen("MA-91")
    user.is_active = False
    user.save()
    r = client.post(ANMELDEN, {"username": "MA-91", "password": TEST_PASSWORT})
    assert r.status_code == 200
    assert "_auth_user_id" not in client.session


def test_erstpasswort_muss_geaendert_werden(client, kennung_anlegen):
    kennung_anlegen("MA-91", muss_aendern=True)
    client.post(ANMELDEN, {"username": "MA-91", "password": TEST_PASSWORT})
    r = client.get(reverse("kern:start"))
    assert r.status_code == 302 and r.url == reverse("konten:passwort_aendern")
    r = client.post(
        reverse("konten:passwort_aendern"),
        {"new_password1": "Neues-Passwort-987", "new_password2": "Neues-Passwort-987"},
    )
    assert r.status_code == 302
    assert client.get(reverse("kern:start")).status_code == 200
    assert not Benutzer.objects.get(kennung="MA-91").muss_passwort_aendern


def test_schwaches_passwort_wird_abgelehnt(client, kennung_anlegen):
    user = kennung_anlegen("MA-91", muss_aendern=True)
    client.force_login(user)
    r = client.post(
        reverse("konten:passwort_aendern"),
        {"new_password1": "12345678", "new_password2": "12345678"},
    )
    assert r.status_code == 200
    assert Benutzer.objects.get(pk=user.pk).muss_passwort_aendern


def test_admin_muss_2fa_einrichten(client, kennung_anlegen):
    admin = kennung_anlegen("MA-99", ist_admin=True)
    client.force_login(admin)
    r = client.get(reverse("verwaltung:kennungen"))
    assert r.status_code == 302 and r.url == reverse("konten:zwei_faktor_einrichten")

    client.get(reverse("konten:zwei_faktor_einrichten"))
    geraet = TOTPDevice.objects.get(user=admin)
    assert not geraet.confirmed
    r = client.post(reverse("konten:zwei_faktor_einrichten"), {"token": "000000"})
    assert r.status_code == 200
    # Nach einem Fehlversuch bremst django-otp kurz (Throttling) – für den Test zurücksetzen
    geraet.refresh_from_db()
    geraet.throttle_reset()
    r = client.post(reverse("konten:zwei_faktor_einrichten"), {"token": _token(geraet)})
    assert r.status_code == 302
    assert client.get(reverse("verwaltung:kennungen")).status_code == 200


def test_mit_2fa_geraet_ist_code_bei_anmeldung_pflicht(client, kennung_anlegen):
    chef = kennung_anlegen("MA-90", ist_vorgesetzt=True)
    geraet = TOTPDevice.objects.create(user=chef, name="t", confirmed=True)
    client.post(ANMELDEN, {"username": "MA-90", "password": TEST_PASSWORT})
    r = client.get(reverse("kern:start"))
    assert r.status_code == 302 and r.url == reverse("konten:zwei_faktor_pruefen")
    r = client.post(reverse("konten:zwei_faktor_pruefen"), {"token": "123456"})
    assert r.status_code == 200
    geraet.refresh_from_db()
    geraet.throttle_reset()
    r = client.post(reverse("konten:zwei_faktor_pruefen"), {"token": _token(geraet)})
    assert r.status_code == 302
    assert client.get(reverse("kern:start")).status_code == 200


def test_2fa_pruefung_kommt_vor_passwortaenderung(client, kennung_anlegen):
    """Wer nur das (zurückgesetzte) Passwort kennt, darf es ohne 2. Faktor nicht ändern."""
    chef = kennung_anlegen("MA-90", ist_vorgesetzt=True, muss_aendern=True)
    TOTPDevice.objects.create(user=chef, name="t", confirmed=True)
    client.force_login(chef)
    r = client.get(reverse("kern:start"))
    assert r.url == reverse("konten:zwei_faktor_pruefen")


def test_htmx_anfrage_bekommt_hx_redirect(client, kennung_anlegen):
    user = kennung_anlegen("MA-91", muss_aendern=True)
    client.force_login(user)
    r = client.get(reverse("kern:start"), headers={"HX-Request": "true"})
    assert r.status_code == 204
    assert r["HX-Redirect"] == reverse("konten:passwort_aendern")


def test_abmelden_nur_per_post(client, kennung_anlegen):
    client.force_login(kennung_anlegen("MA-91"))
    assert client.get(reverse("konten:abmelden")).status_code == 405
    client.post(reverse("konten:abmelden"))
    assert client.get(reverse("kern:start")).status_code == 302


def test_sitzungs_timeout_eingestellt(settings):
    assert settings.SESSION_COOKIE_AGE <= 60 * 60
    assert settings.SESSION_SAVE_EVERY_REQUEST
