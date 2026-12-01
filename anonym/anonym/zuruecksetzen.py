"""Rückübersetzung: Platzhalter in einer beliebigen .docx durch Originalwerte ersetzen.

Arbeitet direkt auf dem WordprocessingML-XML aller Textteile (Hauptdokument, Kopf-/Fußzeilen,
Fuß-/Endnoten, Kommentare) und erfasst dabei auch Text in Tabellen, Textfeldern, Hyperlinks,
Inhaltssteuerelementen und nachverfolgten Änderungen.

Word verteilt Text oft auf mehrere Runs („[PERS“ fett, „ON_1]“ normal). Deshalb wird der Text
eines Absatzes aus allen <w:t>-Elementen zusammengesetzt, Platzhalter darin gesucht und der
Ersatz in den Run geschrieben, in dem der Platzhalter beginnt. Die übrigen beteiligten Runs
werden nur gekürzt – ihre Formatierung (und die aller anderen Runs) bleibt unverändert.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from lxml import etree

from .platzhalter import PLATZHALTER_RX

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

TEXT_TEILE = (
    "wordprocessingml.document.main+xml",
    "wordprocessingml.template.main+xml",
    "ms-word.document.macroEnabled.main+xml",
    "ms-word.template.macroEnabledTemplate.main+xml",
    "wordprocessingml.header+xml",
    "wordprocessingml.footer+xml",
    "wordprocessingml.footnotes+xml",
    "wordprocessingml.endnotes+xml",
    "wordprocessingml.comments+xml",
)


@dataclass
class Statistik:
    ersetzt: Counter = field(default_factory=Counter)
    unbekannt: Counter = field(default_factory=Counter)  # platzhalterähnlich, aber nicht in Tabelle

    @property
    def anzahl(self) -> int:
        return sum(self.ersetzt.values())


def _naechster_absatz(el):
    el = el.getparent()
    while el is not None and el.tag != W + "p":
        el = el.getparent()
    return el


def _absatz_ersetzen(p, rx: re.Pattern, zuordnung: dict[str, str], stat: Statistik) -> bool:
    texte = [t for t in p.iter(W + "t") if _naechster_absatz(t) is p]
    if not texte:
        return False
    anfaenge, pos = [], 0
    for t in texte:
        anfaenge.append(pos)
        pos += len(t.text or "")
    gesamt = "".join(t.text or "" for t in texte)

    for m in PLATZHALTER_RX.finditer(gesamt):
        if m.group() not in zuordnung:
            stat.unbekannt[m.group()] += 1

    treffer = list(rx.finditer(gesamt))
    if not treffer:
        return False

    laengen = [len(t.text or "") for t in texte]  # ursprüngliche Längen

    def index_von(zeichen_pos: int) -> int:
        """Index des <w:t>, das das Zeichen an zeichen_pos (im Originaltext) enthält."""
        for i, (a, l) in enumerate(zip(anfaenge, laengen)):
            if a <= zeichen_pos < a + l:
                return i
        raise AssertionError("Position außerhalb des Absatzes")

    # Von hinten nach vorn: Anfänge und Präfixe vorderer <w:t> bleiben dadurch gültig.
    for m in reversed(treffer):
        s, e = m.span()
        wert = zuordnung[m.group()].replace("\n", " ")
        i_s = index_von(s)
        i_e = index_von(e - 1)
        ts, te = texte[i_s], texte[i_e]
        if i_s == i_e:
            alt = ts.text or ""
            ts.text = alt[: s - anfaenge[i_s]] + wert + alt[e - anfaenge[i_s]:]
        else:
            alt_s, alt_e = ts.text or "", te.text or ""
            ts.text = alt_s[: s - anfaenge[i_s]] + wert
            for t in texte[i_s + 1:i_e]:
                t.text = ""
            te.text = alt_e[e - anfaenge[i_e]:]
            te.set(XML_SPACE, "preserve")
        ts.set(XML_SPACE, "preserve")
        stat.ersetzt[m.group()] += 1
    return True


def _wurzel_bearbeiten(wurzel, rx, zuordnung, stat) -> bool:
    geaendert = False
    for p in wurzel.iter(W + "p"):
        geaendert |= _absatz_ersetzen(p, rx, zuordnung, stat)
    return geaendert


def setze_zurueck(eingabe: str | Path, zuordnung: dict[str, str], ausgabe: str | Path) -> Statistik:
    stat = Statistik()
    if not zuordnung:
        rx = re.compile(r"(?!x)x")
    else:
        schluessel = sorted(zuordnung, key=len, reverse=True)
        rx = re.compile("|".join(re.escape(k) for k in schluessel))

    doc = Document(str(eingabe))
    for teil in doc.part.package.iter_parts():
        ct = teil.content_type or ""
        if not ct.endswith(TEXT_TEILE):
            continue
        if hasattr(teil, "_element"):
            _wurzel_bearbeiten(teil._element, rx, zuordnung, stat)
        else:  # z. B. Fußnoten: python-docx lädt diese nur als Binärteil
            wurzel = etree.fromstring(teil.blob)
            if _wurzel_bearbeiten(wurzel, rx, zuordnung, stat):
                teil._blob = etree.tostring(
                    wurzel, xml_declaration=True, encoding="UTF-8", standalone=True
                )
    doc.save(str(ausgabe))
    return stat
