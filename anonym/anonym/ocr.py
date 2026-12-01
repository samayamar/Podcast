"""OCR für Bild-PDFs mit OCRmyPDF/Tesseract (Deutsch), lokal.

Ergebnis ist ein Text, in dem Seiten durch \\f und Absätze durch eine Leerzeile getrennt sind.
"""

from __future__ import annotations

import logging
import re
import tempfile
from pathlib import Path


class OcrFehler(RuntimeError):
    pass


def pdf_zu_seiten(pdf: str | Path, sprache: str = "deu", drehen: bool = True,
                  entzerren: bool = True) -> list[str]:
    """Führt OCR aus und liefert den Rohtext je Seite."""
    import ocrmypdf

    logging.getLogger("ocrmypdf").setLevel(logging.ERROR)
    pdf = Path(pdf)
    # Privates Temp-Verzeichnis (0700), wird danach vollständig gelöscht
    with tempfile.TemporaryDirectory(prefix="anonym_") as tmp:
        ausgabe = Path(tmp) / "ocr.pdf"
        seitentext = Path(tmp) / "text.txt"
        try:
            ocrmypdf.ocr(
                pdf,
                ausgabe,
                language=[sprache],
                sidecar=seitentext,
                force_ocr=True,          # vorhandene Textebenen ignorieren, immer neu erkennen
                rotate_pages=drehen,
                deskew=entzerren,
                output_type="pdf",
                optimize=0,
                progress_bar=False,
            )
        except Exception as e:  # noqa: BLE001 – OCRmyPDF wirft viele eigene Typen
            # Nur Typ + Dateiname melden, keine Inhalte
            raise OcrFehler(f"OCR fehlgeschlagen für {pdf.name}: {type(e).__name__}: {e}") from None
        roh = seitentext.read_text(encoding="utf-8")
    return roh.split("\f")


# ---------------------------------------------------------------------------
# Text aufbereiten: Absätze und Zeilen
# ---------------------------------------------------------------------------

def _ist_fliesstext(zeilen: list[str]) -> bool:
    """Heuristik: Mehrzeiliger Absatz mit langen, ähnlich breiten Zeilen = umbrochener Fließtext."""
    if len(zeilen) < 2:
        return False
    laengen = [len(z) for z in zeilen]
    maximal = max(laengen)
    if maximal < 45:
        return False  # z. B. Adressblock, Liste
    lang = sum(1 for l in laengen[:-1] if l >= 0.6 * maximal)
    return lang >= 0.7 * (len(zeilen) - 1)


def _zeilen_verbinden(zeilen: list[str]) -> str:
    text = zeilen[0]
    for z in zeilen[1:]:
        if text.endswith("-") and len(text) > 1 and text[-2].isalpha():
            if z[:1].islower():
                text = text[:-1] + z  # Silbentrennung entfernen: „Ver-\nfahren“
            else:
                text = text + z       # Bindestrich behalten: „Groß-\nGerau“
        else:
            text = text + " " + z
    return text


def seiten_aufbereiten(seiten: list[str], zeilenmodus: str = "auto") -> str:
    """zeilenmodus: 'auto' | 'beibehalten' | 'verbinden'."""
    ergebnis = []
    for seite in seiten:
        absaetze = []
        for absatz in re.split(r"\n[ \t]*\n+", seite.strip("\n")):
            zeilen = [re.sub(r"[ \t]+", " ", z).strip() for z in absatz.split("\n")]
            zeilen = [z for z in zeilen if z]
            if not zeilen:
                continue
            if zeilenmodus == "verbinden" or (zeilenmodus == "auto" and _ist_fliesstext(zeilen)):
                absaetze.append(_zeilen_verbinden(zeilen))
            else:
                absaetze.append("\n".join(zeilen))
        ergebnis.append("\n\n".join(absaetze))
    # Leere Seiten am Ende (OCRmyPDF hängt oft ein \f an) entfernen
    while len(ergebnis) > 1 and not ergebnis[-1].strip():
        ergebnis.pop()
    return "\f".join(ergebnis)
