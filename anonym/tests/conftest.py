"""Gemeinsame Fixtures. Alle Tests laufen mit gesperrtem Netzwerk (Offline-Nachweis)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from anonym.offline import netzwerk_sperren  # noqa: E402

netzwerk_sperren()  # vor allen Tests: jede Internet-Verbindung schlägt fehl


@pytest.fixture(scope="session")
def erkenner():
    from anonym.erkennung import Erkenner

    return Erkenner()


@pytest.fixture(scope="session")
def anonymisierer(erkenner):
    from anonym.platzhalter import Anonymisierer

    return Anonymisierer(erkenner)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def enthaelt(text: str, wert: str) -> bool:
    """Wert als ganzes Wort im Text (Leerraum normalisiert)?"""
    return re.search(r"(?<!\w)" + re.escape(norm(wert)) + r"(?!\w)", norm(text)) is not None


OCR_GLEICH = str.maketrans("OoIl", "0011")


def enthaelt_ocr(text: str, wert: str) -> bool:
    """Wie enthaelt(), aber typische OCR-Verwechslungen (O/0, I/l/1) gelten als gleich."""
    return enthaelt(text.translate(OCR_GLEICH), wert.translate(OCR_GLEICH))


def ziffern_leck(text: str, wert: str) -> bool:
    """Steckt die Ziffernfolge eines Werts (≥ 8 Ziffern) irgendwo im Text?"""
    ziffern = re.sub(r"\D", "", wert.translate(OCR_GLEICH))
    if len(ziffern) < 8:
        return False
    return ziffern in re.sub(r"\D", "", text.translate(OCR_GLEICH))


def docx_text(pfad) -> str:
    """Gesamter sichtbarer Text einer .docx inkl. Tabellen, Kopf-/Fußzeilen (über das XML)."""
    from docx import Document

    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    doc = Document(str(pfad))
    teile = []
    for teil in doc.part.package.iter_parts():
        if "wordprocessingml" in (teil.content_type or "") and hasattr(teil, "_element"):
            for p in teil._element.iter(W + "p"):
                stuecke = []
                for el in p.iter(W + "t", W + "br", W + "tab", W + "cr"):
                    stuecke.append(el.text or "" if el.tag == W + "t" else " ")
                teile.append("".join(stuecke))
    return "\n".join(teile)
