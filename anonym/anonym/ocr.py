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


# Seiten über dieser Kantenlänge (Pixel) werden nur für Tesseract verkleinert.
# 7100 px ≈ 600 dpi bei A4 – mehr bringt für die Texterkennung nichts, kostet aber viel
# Arbeitsspeicher (Scans mit 1200 dpi haben ~150 Megapixel pro Seite).
VERKLEINERN_AB = 7100
# Größte erlaubte Seitengröße in Megapixeln (Pillow warnt sonst ab ~89 MP, bricht ab ~179 MP ab)
MAX_MEGAPIXEL = 1000


class _LogSammler(logging.Handler):
    """Sammelt OCRmyPDF-/Tesseract-Meldungen, um sie bei einem Fehler anzeigen zu können.
    Tesseract meldet dort nur technische Hinweise, keinen erkannten Text."""

    def __init__(self):
        super().__init__(level=logging.INFO)
        self.zeilen: list[str] = []

    def emit(self, record):
        try:
            self.zeilen.append(record.getMessage())
        except Exception:  # noqa: BLE001
            pass


def _fehlerbeschreibung(pdf: Path, e: BaseException, log: list[str]) -> str:
    teile = [f"OCR fehlgeschlagen für {pdf.name}: {type(e).__name__}"]
    if str(e).strip():
        teile[0] += f": {str(e).strip()}"
    ursache = e.__cause__
    rc = getattr(ursache, "returncode", None)
    programm = getattr(ursache, "cmd", None)
    if rc is not None:
        name = Path(str(programm[0] if isinstance(programm, (list, tuple)) else programm)).name
        teile.append(f"  Programm: {name}, Rückgabewert {rc}")
        if rc in (-9, 137):
            teile.append(
                "  → Der Prozess wurde vom System beendet, vermutlich zu wenig Arbeitsspeicher.\n"
                "    Abhilfe: weniger Seiten parallel, z. B. --jobs 1, und andere Programme schließen."
            )
        elif rc in (-11, 139):
            teile.append("  → Tesseract ist abgestürzt (Speicherzugriffsfehler).")
    relevante = [z for z in log if z.strip()][-8:]
    if relevante:
        teile.append("  Letzte Meldungen von OCRmyPDF/Tesseract:")
        teile.extend(f"    {z}" for z in relevante)
    teile.append("  Tipp: mit --kein-entzerren --keine-drehung erneut versuchen; "
                 "bei sehr großen Scans --jobs 1.")
    return "\n".join(teile)


def pdf_zu_seiten(pdf: str | Path, sprache: str = "deu", drehen: bool = True,
                  entzerren: bool = True, jobs: int | None = None) -> list[str]:
    """Führt OCR aus und liefert den Rohtext je Seite."""
    import warnings

    import ocrmypdf
    from PIL import Image

    # Große Scans sind legitim: Limit anheben, Warnung unterdrücken
    Image.MAX_IMAGE_PIXELS = MAX_MEGAPIXEL * 1_000_000
    warnings.filterwarnings("ignore", category=Image.DecompressionBombWarning)

    ocr_log = logging.getLogger("ocrmypdf")
    ocr_log.setLevel(logging.INFO)
    ocr_log.propagate = False  # nichts ins Terminal, nur sammeln
    sammler = _LogSammler()
    ocr_log.addHandler(sammler)

    pdf = Path(pdf)
    # Privates Temp-Verzeichnis (0700), wird danach vollständig gelöscht
    try:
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
                    jobs=jobs,
                    max_image_mpixels=MAX_MEGAPIXEL,
                    tesseract_downsample_large_images=True,
                    tesseract_downsample_above=VERKLEINERN_AB,
                )
            except Exception as e:  # noqa: BLE001 – OCRmyPDF wirft viele eigene Typen
                raise OcrFehler(_fehlerbeschreibung(pdf, e, sammler.zeilen)) from None
            roh = seitentext.read_text(encoding="utf-8")
    finally:
        ocr_log.removeHandler(sammler)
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
