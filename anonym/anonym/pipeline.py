"""Ablauf für eine Datei: konvertieren (PDF -> anonym.docx + Bericht + Zuordnung) und zurücksetzen."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import tresor
from .bericht import erstelle_bericht
from .docx_export import text_zu_docx
from .ocr import pdf_zu_seiten, seiten_aufbereiten
from .platzhalter import Anonymisierer, Ergebnis
from .zuruecksetzen import Statistik, setze_zurueck

ENDUNG_ZUORDNUNG = "_zuordnung.enc"


class AusgabeExistiert(FileExistsError):
    pass


@dataclass
class Ausgaben:
    docx: Path
    bericht: Path
    zuordnung: Path


def ausgabepfade(pdf: Path, ordner: Path, bericht_klartext: bool) -> Ausgaben:
    stamm = pdf.stem
    return Ausgaben(
        docx=ordner / f"{stamm}_anonym.docx",
        bericht=ordner / (f"{stamm}_bericht.txt" if bericht_klartext else f"{stamm}_bericht.enc"),
        zuordnung=ordner / f"{stamm}{ENDUNG_ZUORDNUNG}",
    )


def _pruefe_frei(pfade: list[Path], ueberschreiben: bool) -> None:
    if ueberschreiben:
        return
    vorhanden = [p.name for p in pfade if p.exists()]
    if vorhanden:
        raise AusgabeExistiert(
            "Ausgabedatei existiert bereits: " + ", ".join(vorhanden) + " (--ueberschreiben verwenden)"
        )


def konvertiere(
    pdf: Path,
    ordner: Path,
    anonymisierer: Anonymisierer,
    passwort: str,
    *,
    bericht_klartext: bool = False,
    zeilenmodus: str = "auto",
    drehen: bool = True,
    entzerren: bool = True,
    jobs: int | None = None,
    ueberschreiben: bool = False,
    kdf_n_log2: int = tresor.STANDARD_N_LOG2,
) -> tuple[Ausgaben, Ergebnis]:
    pdf = Path(pdf)
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    aus = ausgabepfade(pdf, ordner, bericht_klartext)
    _pruefe_frei([aus.docx, aus.bericht, aus.zuordnung], ueberschreiben)

    seiten = pdf_zu_seiten(pdf, drehen=drehen, entzerren=entzerren, jobs=jobs)
    text = seiten_aufbereiten(seiten, zeilenmodus)
    ergebnis = anonymisierer.anonymisiere(text)

    text_zu_docx(ergebnis.text_anonym, aus.docx)
    jetzt = datetime.now().isoformat(timespec="seconds")
    tresor.speichern(
        aus.zuordnung,
        {"art": "zuordnung", "version": 1, "quelle": pdf.name, "erstellt": jetzt,
         "zuordnung": ergebnis.zuordnung},
        passwort,
        n_log2=kdf_n_log2,
    )
    bericht = erstelle_bericht(ergebnis, pdf.name)
    if bericht_klartext:
        fd = os.open(aus.bericht, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(bericht)
    else:
        tresor.speichern(
            aus.bericht,
            {"art": "bericht", "version": 1, "quelle": pdf.name, "erstellt": jetzt, "text": bericht},
            passwort,
            n_log2=kdf_n_log2,
        )
    return aus, ergebnis


def lade_zuordnung(pfad: Path, passwort: str) -> dict[str, str]:
    daten = tresor.laden(pfad, passwort)
    if daten.get("art") != "zuordnung":
        raise tresor.TresorFehler(f"{Path(pfad).name} ist keine Zuordnungsdatei.")
    return daten["zuordnung"]


def finde_zuordnung(docx: Path, suchordner: list[Path]) -> Path | None:
    """Sucht <basis>_zuordnung.enc, wobei der Name der .docx mit <basis> beginnt (längster Treffer)."""
    beste: Path | None = None
    for ordner in suchordner:
        for kandidat in ordner.glob(f"*{ENDUNG_ZUORDNUNG}"):
            basis = kandidat.name[: -len(ENDUNG_ZUORDNUNG)]
            if docx.stem.startswith(basis) and (beste is None or len(basis) > len(beste.name)):
                beste = kandidat
    return beste


def zuruecksetzen(docx: Path, zuordnung: dict[str, str], ausgabe: Path,
                  ueberschreiben: bool = False) -> Statistik:
    _pruefe_frei([ausgabe], ueberschreiben)
    if Path(docx).resolve() == Path(ausgabe).resolve():
        raise AusgabeExistiert("Eingabe und Ausgabe dürfen nicht dieselbe Datei sein.")
    return setze_zurueck(docx, zuordnung, ausgabe)
