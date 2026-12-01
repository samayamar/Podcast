"""Prüfbericht: Übersicht aller Treffer und Hinweise auf möglicherweise Übersehenes.

Achtung: Der Bericht enthält Originalwerte und Kontext und wird deshalb standardmäßig
verschlüsselt gespeichert.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from .erkennung import TYPEN
from .platzhalter import Ergebnis

KONTEXT = 40


def _seite(text: str, pos: int) -> int:
    return text.count("\f", 0, pos) + 1


def _kontext(text: str, s: int, e: int) -> str:
    links = text[max(0, s - KONTEXT):s]
    rechts = text[e:e + KONTEXT]
    def flach(x: str) -> str:
        return x.replace("\f", " ⏏ ").replace("\n", " ⏎ ")
    return f"…{flach(links)}«{flach(text[s:e])}»{flach(rechts)}…"


def erstelle_bericht(ergebnis: Ergebnis, quelle: str) -> str:
    text = ergebnis.text_original
    zeilen: list[str] = []
    a = zeilen.append
    seiten = text.count("\f") + 1

    a("ANONYMISIERUNG – PRÜFBERICHT")
    a("=" * 78)
    a(f"Quelle:   {quelle}")
    a(f"Erstellt: {datetime.now():%d.%m.%Y %H:%M}")
    a(f"Seiten: {seiten}   Treffer: {len(ergebnis.treffer)}   "
      f"Platzhalter: {len(ergebnis.zuordnung)}   Prüfhinweise: {len(ergebnis.hinweise)}")
    a("")

    a("ÜBERSICHT NACH TYP")
    a("-" * 78)
    anzahl = Counter(t.typ for t in ergebnis.treffer)
    werte = Counter(typ for typ, _ph in {(t.typ, t.platzhalter) for t in ergebnis.treffer})
    for typ in sorted(anzahl, key=lambda x: (TYPEN.index(x) if x in TYPEN else 99, x)):
        a(f"  {typ:<14} {anzahl[typ]:>4} Treffer   {werte[typ]:>3} Platzhalter")
    a("")

    a("ZUORDNUNG (Platzhalter → Original)")
    a("-" * 78)
    haeufigkeit = Counter(t.platzhalter for t in ergebnis.treffer)
    breite = max((len(p) for p in ergebnis.zuordnung), default=10)
    for ph, original in ergebnis.zuordnung.items():
        a(f"  {ph:<{breite}}  {original}   ({haeufigkeit[ph]}×)")
    a("")

    a("ALLE TREFFER IM KONTEXT")
    a("-" * 78)
    for t in ergebnis.treffer:
        a(f"  S.{_seite(text, t.start):<3} {t.platzhalter:<{breite}}  {t.typ:<13} [{t.quelle}]")
        a(f"        {_kontext(text, t.start, t.ende)}")
    a("")

    a("PRÜFHINWEISE – bitte kontrollieren, ob hier etwas übersehen wurde")
    a("-" * 78)
    if not ergebnis.hinweise:
        a("  (keine)")
    for h in ergebnis.hinweise:
        a(f"  S.{_seite(text, h.start):<3} {h.art}: „{h.text}“")
        a(f"        {_kontext(text, h.start, h.ende)}")
    a("")
    a("Hinweis: Automatische Erkennung ist nie vollständig. Bitte das anonymisierte Dokument")
    a("vor der Weitergabe durchsehen. Fehlende Begriffe über --immer, Fehlalarme über --nie.")
    return "\n".join(zeilen) + "\n"
