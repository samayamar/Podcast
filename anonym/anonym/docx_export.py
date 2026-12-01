"""Export des (anonymisierten) Texts als Word-Datei."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.text import WD_BREAK
from docx.shared import Pt


def text_zu_docx(text: str, pfad: str | Path) -> None:
    """Seiten (\\f) -> Seitenumbruch, Absätze (Leerzeile) -> Word-Absatz,
    einfache Zeilenumbrüche -> Zeilenumbruch innerhalb des Absatzes."""
    doc = Document()
    stil = doc.styles["Normal"]
    stil.font.name = "Calibri"
    stil.font.size = Pt(11)
    stil.paragraph_format.space_after = Pt(8)

    # Metadaten neutral halten (keine Rückschlüsse auf Personen/Quelle)
    cp = doc.core_properties
    cp.author = ""
    cp.last_modified_by = ""
    cp.title = ""
    cp.subject = ""
    cp.comments = ""
    cp.keywords = ""
    cp.created = datetime(2000, 1, 1)
    cp.modified = datetime(2000, 1, 1)
    cp.revision = 1

    seiten = text.split("\f")
    for i, seite in enumerate(seiten):
        absaetze = [a for a in seite.split("\n\n") if a.strip()] or [""]
        for j, absatz in enumerate(absaetze):
            p = doc.add_paragraph()
            zeilen = absatz.split("\n")
            for k, zeile in enumerate(zeilen):
                run = p.add_run(zeile)
                if k < len(zeilen) - 1:
                    run.add_break()
            if i < len(seiten) - 1 and j == len(absaetze) - 1:
                p.add_run().add_break(WD_BREAK.PAGE)
    doc.save(str(pfad))
