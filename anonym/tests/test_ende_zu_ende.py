"""Ende-zu-Ende mit echter OCR: synthetisches Bild-PDF -> anonym.docx -> zurückgesetzte .docx."""

import io
import socket
import sys

import pytest

from anonym import tresor
from anonym.cli import main
from anonym.offline import NetzwerkGesperrt
from anonym.pipeline import konvertiere, lade_zuordnung
from anonym.platzhalter import PLATZHALTER_RX
from anonym.zuruecksetzen import setze_zurueck
from conftest import docx_text, enthaelt_ocr, ziffern_leck
from synthetisch import dokument_zu_pdf, erzeuge_dokument


def test_pdf_hat_keine_textebene(tmp_path):
    import pikepdf

    pdf = dokument_zu_pdf(erzeuge_dokument(1), tmp_path / "t.pdf")
    with pikepdf.open(pdf) as p:
        for seite in p.pages:
            inhalt = b"".join(s.read_bytes() for s in (seite.Contents if isinstance(seite.Contents, pikepdf.Array) else [seite.Contents]))
            assert b"Tj" not in inhalt and b"TJ" not in inhalt  # keine Textoperatoren


@pytest.mark.parametrize("seed, rauschen", [(101, False), (202, True), (303, True)])
def test_ocr_anonymisieren_zuruecksetzen(anonymisierer, tmp_path, seed, rauschen):
    dok = erzeuge_dokument(seed)
    pdf = dokument_zu_pdf(dok, tmp_path / f"brief_{seed}.pdf", rauschen=rauschen)

    aus, erg = konvertiere(pdf, tmp_path, anonymisierer, "test-passwort", kdf_n_log2=12)

    # Ausgabedateien wie spezifiziert
    assert aus.docx.name == f"brief_{seed}_anonym.docx"
    assert aus.bericht.name == f"brief_{seed}_bericht.enc"
    assert aus.zuordnung.name == f"brief_{seed}_zuordnung.enc"

    # OCR hat die Testwerte gelesen (bis auf typische Verwechslungen O/0, I/l/1).
    # Ohne Rauschen müssen alle Werte lesbar sein, mit Rauschen mindestens 90 %.
    gelesen = [(t, w) for t, w in dok.pii if enthaelt_ocr(erg.text_original, w)]
    if not rauschen:
        assert len(gelesen) == len(dok.pii), f"OCR-Fehler: {set(dok.pii) - set(gelesen)}"
    assert len(gelesen) >= 0.9 * len(dok.pii)
    assert erg.text_original.count("\f") == 1  # Seitenumbruch erhalten

    # Anonymisierte Word-Datei enthält keinen Testwert – auch nicht in OCR-Schreibweise
    # oder als bloße Ziffernfolge
    anonym_text = docx_text(aus.docx)
    uebersehen = [(t, w) for t, w in dok.pii
                  if enthaelt_ocr(anonym_text, w) or ziffern_leck(anonym_text, w)]
    assert not uebersehen, f"nicht anonymisiert: {uebersehen}"
    assert "[PERSON_1]" in anonym_text

    # Seitenumbruch im Word-Dokument
    from docx import Document
    xml = Document(aus.docx).element.xml
    assert 'w:type="page"' in xml

    # Bericht ist verschlüsselt und enthält alle Platzhalter
    assert b"PERSON" not in aus.bericht.read_bytes()
    bericht = tresor.laden(aus.bericht, "test-passwort")["text"]
    for ph in erg.zuordnung:
        assert ph in bericht

    # Rückübersetzung
    zuordnung = lade_zuordnung(aus.zuordnung, "test-passwort")
    echt = tmp_path / f"brief_{seed}_echt.docx"
    stat = setze_zurueck(aus.docx, zuordnung, echt)
    echt_text = docx_text(echt)
    assert not PLATZHALTER_RX.search(echt_text)
    for typ, wert in gelesen:
        assert enthaelt_ocr(echt_text, wert), f"{typ} {wert!r} fehlt nach Rückübersetzung"
    assert stat.anzahl == len(erg.treffer)
    # Zeichengenau: zurückgesetzter Text == OCR-Text
    from docx import Document as D
    import re as _re
    haupt = " ".join(p.text for p in D(echt).paragraphs)
    assert _re.sub(r"\s+", " ", haupt).strip() == _re.sub(r"\s+", " ", erg.text_original).strip()


def test_kommandozeile_ordner(tmp_path, monkeypatch, capsys):
    eingang = tmp_path / "eingang"
    eingang.mkdir()
    doks = {}
    for seed in (11, 12):
        doks[seed] = erzeuge_dokument(seed)
        dokument_zu_pdf(doks[seed], eingang / f"akte_{seed}.pdf")
    ausgang = tmp_path / "ausgang"

    monkeypatch.setattr(sys, "stdin", io.StringIO("sehr-geheim-42\n"))
    assert main(["konvertieren", str(eingang), "-o", str(ausgang), "--passwort-stdin"]) == 0
    for seed in doks:
        for endung in ("_anonym.docx", "_bericht.enc", "_zuordnung.enc"):
            assert (ausgang / f"akte_{seed}{endung}").exists()

    # Zweiter Lauf ohne --ueberschreiben bricht für die Dateien ab
    monkeypatch.setattr(sys, "stdin", io.StringIO("sehr-geheim-42\n"))
    assert main(["konvertieren", str(eingang), "-o", str(ausgang), "--passwort-stdin"]) == 1

    # Ganzer Ordner zurücksetzen, Zuordnungen werden automatisch gefunden
    monkeypatch.setattr(sys, "stdin", io.StringIO("sehr-geheim-42\n"))
    assert main(["zuruecksetzen", str(ausgang), "--passwort-stdin"]) == 0
    for seed, dok in doks.items():
        echt = ausgang / f"akte_{seed}_anonym_echt.docx"
        text = docx_text(echt)
        for typ, wert in dok.pii:
            assert enthaelt_ocr(text, wert), f"{typ} {wert!r} fehlt"

    # Einzeldatei mit expliziter Zuordnung und Ausgabedatei (Beispiel aus der Anleitung)
    monkeypatch.setattr(sys, "stdin", io.StringIO("sehr-geheim-42\n"))
    ziel = tmp_path / "datei_echt.docx"
    assert main(["zuruecksetzen", str(ausgang / "akte_11_anonym.docx"),
                 str(ausgang / "akte_11_zuordnung.enc"), "-o", str(ziel), "--passwort-stdin"]) == 0
    assert enthaelt_ocr(docx_text(ziel), doks[11].pii[0][1])

    # Falsches Passwort
    monkeypatch.setattr(sys, "stdin", io.StringIO("falsch-falsch\n"))
    assert main(["anzeigen", str(ausgang / "akte_11_zuordnung.enc"), "--passwort-stdin"]) == 1

    # Bericht anzeigen
    capsys.readouterr()
    monkeypatch.setattr(sys, "stdin", io.StringIO("sehr-geheim-42\n"))
    assert main(["anzeigen", str(ausgang / "akte_11_bericht.enc"), "--passwort-stdin"]) == 0
    assert "PRÜFBERICHT" in capsys.readouterr().out


def test_netzwerk_ist_gesperrt():
    with pytest.raises(NetzwerkGesperrt):
        socket.create_connection(("example.org", 443), timeout=1)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(NetzwerkGesperrt):
            s.connect(("93.184.216.34", 80))
    finally:
        s.close()
    with pytest.raises(NetzwerkGesperrt):
        socket.getaddrinfo("example.org", 443)
