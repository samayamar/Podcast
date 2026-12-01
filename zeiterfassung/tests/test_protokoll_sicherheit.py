import re
from pathlib import Path

import pytest
from django.conf import settings
from django.db import DatabaseError, transaction
from django.urls import reverse

from kern.ip import kuerze_ip
from protokoll.models import Bereich, Eintrag, ProtokollUnveraenderbar, protokolliere

pytestmark = pytest.mark.django_db


def test_protokoll_eintrag_nicht_aenderbar(team):
    e = protokolliere(akteur=team["admin"], bereich=Bereich.VERWALTUNG, aktion="Test")
    e.aktion = "manipuliert"
    with pytest.raises(ProtokollUnveraenderbar):
        e.save()


def test_datenbank_trigger_verhindert_update(team):
    e = protokolliere(akteur=team["admin"], bereich=Bereich.VERWALTUNG, aktion="Test")
    with pytest.raises(DatabaseError), transaction.atomic():
        Eintrag.objects.filter(pk=e.pk).update(aktion="manipuliert")
    assert Eintrag.objects.get(pk=e.pk).aktion == "Test"


def test_akteur_darf_beim_loeschen_der_kennung_entfernt_werden(team):
    e = protokolliere(
        akteur=team["ma2"], betroffen=team["ma1"], bereich=Bereich.ZEIT, aktion="Test"
    )
    team["ma2"].delete()
    e.refresh_from_db()
    assert e.akteur is None and e.akteur_kennung == "MA-92"


@pytest.mark.parametrize(
    "ip,erwartet",
    [
        ("203.0.113.42", "203.0.113.0"),
        ("2001:db8:abcd:12:1:2:3:4", "2001:db8:abcd::"),
        ("unsinn", ""),
        (None, ""),
    ],
)
def test_ip_wird_gekuerzt(ip, erwartet):
    assert kuerze_ip(ip) == erwartet


def test_sicherheitsheader(client, team, anmelden):
    anmelden(team["ma1"])
    r = client.get(reverse("kern:start"))
    csp = r["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "script-src 'self'" in csp
    assert "unsafe-inline" not in csp
    assert r["X-Frame-Options"] == "DENY"
    assert r["Cache-Control"] == "no-store"


def test_gesundheit_ohne_anmeldung(client, db):
    assert client.get(reverse("kern:gesundheit")).content == b"ok"


BASIS = Path(settings.BASE_DIR)
EXTERN = re.compile(r"""(?:src|href|url\()\s*=?\s*["']?(?:https?:)?//""", re.I)


def _dateien(*muster):
    for m in muster:
        yield from (p for p in BASIS.glob(m) if "vendor" not in p.parts)


def test_keine_externen_ressourcen_in_templates_und_css():
    funde = [
        str(p)
        for p in _dateien("templates/**/*.html", "static/**/*.css", "*/templates/**/*.html")
        if EXTERN.search(p.read_text(encoding="utf-8"))
    ]
    assert funde == []


def test_keine_inline_styles_oder_skripte_in_templates():
    for p in _dateien("templates/**/*.html", "*/templates/**/*.html"):
        text = p.read_text(encoding="utf-8")
        assert " style=" not in text, p
        assert "<style" not in text, p
        assert re.search(r"<script(?![^>]*\bsrc=)", text) is None, p
