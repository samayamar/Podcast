"""Rückübersetzung in .docx: zerstückelte Runs, Formatierung, Tabellen, Kopf-/Fußzeilen usw."""

import random
import re
import zipfile

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from anonym.docx_export import text_zu_docx
from anonym.platzhalter import PLATZHALTER_RX
from anonym.zuruecksetzen import setze_zurueck
from conftest import docx_text, enthaelt
from synthetisch import erzeuge_dokument

ZUORDNUNG = {
    "[PERSON_1]": "Grete Hülsbeck",
    "[PERSON_1_NACHNAME]": "Hülsbeck",
    "[IBAN_1]": "DE89 3704 0044 0532 0130 00",
    "[PLZ_ORT_1]": "38440 Wolfsburg",
    "[PLZ_ORT_1_ORT]": "Wolfsburg",
    "[EMAIL_1]": "g.huelsbeck@example.org",
    "[ADRESSE_1]": "Am Anger 4",
    "[AKTENZEICHEN_1]": "7 C 88/25",
}


def _hyperlink(absatz, teile):
    """Hyperlink mit mehreren Runs anhängen (python-docx hat dafür keine API)."""
    rid = absatz.part.relate_to("https://example.org",
                                "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                                is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    for t in teile:
        r = OxmlElement("w:r")
        te = OxmlElement("w:t")
        te.text = t
        te.set(qn("xml:space"), "preserve")
        r.append(te)
        h.append(r)
    absatz._p.append(h)


def _fussnoten_einfuegen(pfad):
    """Fußnoten-Teil mit zerstückeltem Platzhalter direkt ins ZIP schreiben."""
    fussnoten = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:footnote w:id="1"><w:p><w:r><w:t xml:space="preserve">Vgl. Akte [AKTENZ</w:t></w:r>'
        '<w:r><w:rPr><w:i/></w:rPr><w:t>EICHEN_1]</w:t></w:r></w:p></w:footnote></w:footnotes>'
    )
    tmp = pfad.with_suffix(".tmp")
    with zipfile.ZipFile(pfad) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            daten = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                daten = daten.replace(
                    b"</Types>",
                    b'<Override PartName="/word/footnotes.xml" ContentType="application/'
                    b'vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/></Types>',
                )
            if item.filename == "word/_rels/document.xml.rels":
                daten = daten.replace(
                    b"</Relationships>",
                    b'<Relationship Id="rIdFn1" Type="http://schemas.openxmlformats.org/'
                    b'officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>'
                    b"</Relationships>",
                )
            zout.writestr(item, daten)
        zout.writestr("word/footnotes.xml", fussnoten)
    tmp.replace(pfad)


def test_zerstueckelte_runs_und_formatierung(tmp_path):
    doc = Document()
    p = doc.add_paragraph("Sehr geehrte ")
    r1 = p.add_run("[PER")
    r1.bold = True
    r2 = p.add_run("SON_")
    r2.italic = True
    r3 = p.add_run("1] und Kollegen,")
    r3.underline = True

    doc.add_paragraph("IBAN: [IBAN_1], Ort: [PLZ_ORT_1_ORT], PLZ/Ort: [PLZ_ORT_1].")

    p = doc.add_paragraph()
    p.add_run("[PERSON_1][EM")
    r = p.add_run("AIL_1]")
    r.font.size = Pt(20)
    r.font.color.rgb = RGBColor(0xC0, 0, 0)

    tabelle = doc.add_table(rows=1, cols=2)
    tabelle.cell(0, 0).text = "[ADRESSE_1]"
    zelle = tabelle.cell(0, 1).paragraphs[0]
    zelle.add_run("[PLZ_")
    zelle.add_run("ORT_1]").bold = True

    doc.sections[0].header.paragraphs[0].text = "Akte [AKTENZEICHEN_1]"
    fuss = doc.sections[0].footer.paragraphs[0]
    fuss.add_run("Seite 1 – [PERSON_1_")
    fuss.add_run("NACHNAME]").italic = True

    p = doc.add_paragraph("Link: ")
    _hyperlink(p, ["[EMA", "IL_", "1]"])

    doc.add_paragraph("Unbekannt: [PERSON_99] bleibt stehen.")

    ein = tmp_path / "ein.docx"
    aus = tmp_path / "aus.docx"
    doc.save(ein)
    _fussnoten_einfuegen(ein)

    stat = setze_zurueck(ein, ZUORDNUNG, aus)

    ergebnis = Document(aus)
    absatz = ergebnis.paragraphs[0]
    assert absatz.text == "Sehr geehrte Grete Hülsbeck und Kollegen,"
    # Formatierung der beteiligten Runs bleibt erhalten
    runs = absatz.runs
    assert runs[1].text == "Grete Hülsbeck" and runs[1].bold
    assert runs[2].text == "" and runs[2].italic
    assert runs[3].text == " und Kollegen," and runs[3].underline

    assert ergebnis.paragraphs[1].text == (
        "IBAN: DE89 3704 0044 0532 0130 00, Ort: Wolfsburg, PLZ/Ort: 38440 Wolfsburg."
    )
    r = ergebnis.paragraphs[2].runs
    assert ergebnis.paragraphs[2].text == "Grete Hülsbeckg.huelsbeck@example.org"
    assert r[1].font.size == Pt(20) and r[1].font.color.rgb == RGBColor(0xC0, 0, 0)

    t = ergebnis.tables[0]
    assert t.cell(0, 0).text == "Am Anger 4"
    assert t.cell(0, 1).text == "38440 Wolfsburg"
    assert t.cell(0, 1).paragraphs[0].runs[0].text == "38440 Wolfsburg"

    assert ergebnis.sections[0].header.paragraphs[0].text == "Akte 7 C 88/25"
    assert ergebnis.sections[0].footer.paragraphs[0].text == "Seite 1 – Hülsbeck"

    gesamt = docx_text(aus)
    assert "Link: g.huelsbeck@example.org" in gesamt
    assert "[PERSON_99]" in gesamt
    assert stat.unbekannt == {"[PERSON_99]": 1}

    with zipfile.ZipFile(aus) as z:
        fussnoten = z.read("word/footnotes.xml").decode()
    assert "Vgl. Akte 7 C" in fussnoten and "88/25" in fussnoten
    assert "AKTENZ" not in fussnoten

    assert not PLATZHALTER_RX.search(gesamt.replace("[PERSON_99]", ""))


def _extern_umformatieren(ein, aus, seed):
    """Simuliert Bearbeitung in Word/LibreOffice: Runs zerstückeln, Schrift ändern, Tabelle,
    Kopfzeile, Absätze verschieben."""
    rnd = random.Random(seed)
    doc = Document(ein)
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(12)
    texte = []
    for p in doc.paragraphs:
        text = p.text
        texte.append(text)
        for r in list(p.runs):
            r._r.getparent().remove(r._r)
        i = 0
        while i < len(text):
            n = rnd.randint(1, 5)
            run = p.add_run(text[i:i + n])
            run.bold = rnd.random() < 0.3
            run.italic = rnd.random() < 0.2
            run.font.size = Pt(rnd.choice([10, 11, 12, 14]))
            i += n
    # Einige Absätze zusätzlich in eine Tabelle kopieren
    kandidaten = [t for t in texte if PLATZHALTER_RX.search(t)]
    tabelle = doc.add_table(rows=len(kandidaten[:4]), cols=1)
    for zeile, text in zip(tabelle.rows, kandidaten[:4]):
        zp = zeile.cells[0].paragraphs[0]
        mitte = len(text) // 2
        zp.add_run(text[:mitte]).bold = True
        zp.add_run(text[mitte:])
    ph = PLATZHALTER_RX.findall("\n".join(texte))[0]
    kopf = doc.sections[0].header.paragraphs[0]
    kopf.add_run("Betrifft: " + ph[:4])
    kopf.add_run(ph[4:]).italic = True
    doc.save(aus)
    return ph


def test_extern_umformatiertes_dokument(anonymisierer, tmp_path):
    for seed in (3, 17, 42):
        dok = erzeuge_dokument(seed)
        erg = anonymisierer.anonymisiere(dok.text)
        anonym = tmp_path / f"anonym_{seed}.docx"
        text_zu_docx(erg.text_anonym, anonym)
        bearbeitet = tmp_path / f"bearbeitet_{seed}.docx"
        kopf_ph = _extern_umformatieren(anonym, bearbeitet, seed)
        echt = tmp_path / f"echt_{seed}.docx"
        stat = setze_zurueck(bearbeitet, erg.zuordnung, echt)

        text = docx_text(echt)
        assert not PLATZHALTER_RX.search(text), "Platzhalter übrig geblieben"
        for typ, wert in dok.pii:
            assert enthaelt(text, wert), f"{typ} {wert!r} fehlt nach Rückübersetzung"
        assert "Betrifft: " + erg.zuordnung[kopf_ph] in text
        assert not stat.unbekannt
        # Hauptteil ist zeichengenau wieder das Original
        haupt = "\n".join(p.text for p in Document(echt).paragraphs)
        erwartet = re.sub(r"\s+", " ", dok.text)
        assert re.sub(r"\s+", " ", haupt).strip() == erwartet.strip()


def test_platzhalter_in_textfeld(tmp_path):
    """Text in Textfeldern (w:txbxContent) wird ebenfalls ersetzt."""
    doc = Document()
    p = doc.add_paragraph()
    run = p.add_run()
    txbx = OxmlElement("w:txbxContent")
    inner_p = OxmlElement("w:p")
    for teil in ("[PERSON", "_1]"):
        r = OxmlElement("w:r")
        t = OxmlElement("w:t")
        t.text = teil
        r.append(t)
        inner_p.append(r)
    txbx.append(inner_p)
    run._r.append(txbx)  # vereinfachte Struktur, genügt für den Test der Absatzlogik
    ein, aus = tmp_path / "ein.docx", tmp_path / "aus.docx"
    doc.save(ein)
    stat = setze_zurueck(ein, ZUORDNUNG, aus)
    assert stat.ersetzt["[PERSON_1]"] == 1
    assert "Grete Hülsbeck" in docx_text(aus)
