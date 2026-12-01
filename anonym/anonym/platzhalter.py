"""Konsistente Platzhalter-Vergabe: aus Funden wird anonymisierter Text + Zuordnungstabelle."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .erkennung import HINWEIS_TYPEN, PRIORITAET, TYPEN, Erkenner, Fund
from .recognizer import NAMEWORT, NICHT_NAME, PARTIKEL

NUMERISCHE_TYPEN = {"IBAN", "TELEFON", "STEUER_ID", "SV_NUMMER"}
# Diese Typen dürfen bei Überlappung zugeschnitten werden (NER-Spannen sind oft zu lang)
ZUSCHNEIDBAR = {"PERSON", "ORT", "ORGANISATION"}
ZWISCHENRAUM = r"(?:[ \t]+|[ \t]*\n[ \t]*)"  # Leerzeichen oder einfacher Zeilenumbruch

PLATZHALTER_RX = re.compile(r"\[[A-ZÄÖÜ][A-ZÄÖÜ_]*_\d+(?:_[A-ZÄÖÜ]+)?\]")


@dataclass
class Treffer:
    start: int
    ende: int
    typ: str
    quelle: str
    score: float
    original: str
    platzhalter: str = ""
    teil: str | None = None  # "VORNAME"/"NACHNAME" bei Namensteilen


@dataclass
class Hinweis:
    start: int
    ende: int
    art: str
    text: str


@dataclass
class Ergebnis:
    text_original: str
    text_anonym: str
    treffer: list[Treffer]
    zuordnung: dict[str, str]
    hinweise: list[Hinweis] = field(default_factory=list)


def normalisiere(typ: str, wert: str) -> str:
    w = re.sub(r"\s+", " ", wert).strip()
    if typ in NUMERISCHE_TYPEN:
        return re.sub(r"[\s\-/()]", "", w).upper()
    return w.casefold()


def lies_begriffsliste(pfad: str | Path | None) -> list[str]:
    """Eine Zeile pro Begriff; '#' leitet Kommentare ein; leere Zeilen werden ignoriert."""
    if not pfad:
        return []
    zeilen = Path(pfad).read_text(encoding="utf-8").splitlines()
    return [z.strip() for z in zeilen if z.strip() and not z.strip().startswith("#")]


def _flex_muster(wert: str, gross_auch: bool = True) -> re.Pattern:
    teile = wert.split()
    kern = ZWISCHENRAUM.join(re.escape(t) for t in teile)
    alternativen = [kern]
    if gross_auch and wert.upper() != wert:
        alternativen.append(ZWISCHENRAUM.join(re.escape(t.upper()) for t in teile))
    return re.compile(r"(?<!\w)(?:" + "|".join(alternativen) + r")(?!\w)")


def _ueberlappt(s: int, e: int, belegt: list[tuple[int, int]]) -> bool:
    return any(s < be and bs < e for bs, be in belegt)


def _abziehen(s: int, e: int, belegt: list[tuple[int, int]]) -> list[tuple[int, int]]:
    stuecke = [(s, e)]
    for bs, be in belegt:
        neu = []
        for ps, pe in stuecke:
            if pe <= bs or be <= ps:
                neu.append((ps, pe))
                continue
            if ps < bs:
                neu.append((ps, bs))
            if be < pe:
                neu.append((be, pe))
        stuecke = neu
    return stuecke


def _saeubern(text: str, s: int, e: int) -> tuple[int, int] | None:
    while s < e and not (text[s].isalnum()):
        s += 1
    while e > s and not (text[e - 1].isalnum() or text[e - 1] == "."):
        e -= 1
    if len(re.sub(r"\W", "", text[s:e])) < 2:
        return None
    return s, e


class Anonymisierer:
    def __init__(
        self,
        erkenner: Erkenner,
        immer: list[str] | None = None,
        nie: list[str] | None = None,
        ohne_typen: set[str] | None = None,
        mit_organisationen: bool = False,
    ):
        self.erkenner = erkenner
        self.immer = self._immer_aufbereiten(immer or [])
        self.nie = [n for n in (nie or []) if n.strip()]
        self.aktiv = (set(TYPEN) - set(ohne_typen or set())) | (
            {"ORGANISATION"} if mit_organisationen else set()
        )

    @staticmethod
    def _immer_aufbereiten(eintraege: list[str]) -> list[tuple[str, str]]:
        """Einträge 'Begriff' oder 'Begriff | TYP'."""
        ergebnis = []
        for e in eintraege:
            if "|" in e:
                begriff, typ = (x.strip() for x in e.rsplit("|", 1))
                typ = re.sub(r"[^A-ZÄÖÜ_]", "_", typ.upper()) or "BEGRIFF"
            else:
                begriff, typ = e.strip(), "BEGRIFF"
            if begriff:
                ergebnis.append((begriff, typ))
        return ergebnis

    # ------------------------------------------------------------------
    def anonymisiere(self, text: str) -> Ergebnis:
        funde = self.erkenner.finde(text)

        # 1) Immer-Liste (höchste Priorität)
        kandidaten: list[tuple[int, Fund]] = []
        for begriff, typ in self.immer:
            rx = re.compile(_flex_muster(begriff, gross_auch=False).pattern, re.I)
            for m in rx.finditer(text):
                kandidaten.append(
                    (100, Fund(m.start(), m.end(), typ, "Immer-Liste", 1.0, m.group()))
                )

        # 2) Nie-Liste: Zonen, in denen nichts anonymisiert wird
        nie_zonen: list[tuple[int, int]] = []
        nie_norm = {n.strip().casefold() for n in self.nie}
        for begriff in self.nie:
            rx = re.compile(_flex_muster(begriff, gross_auch=False).pattern, re.I)
            nie_zonen.extend(m.span() for m in rx.finditer(text))

        def in_nie_zone(s: int, e: int) -> bool:
            return any(zs <= s and e <= ze for zs, ze in nie_zonen)

        for f in funde:
            if f.typ not in self.aktiv:
                continue
            if in_nie_zone(f.start, f.ende) or normalisiere("", f.text) in nie_norm:
                continue
            kandidaten.append((PRIORITAET.get(f.typ, 10), f))

        # 3) Überlappungen auflösen: höhere Priorität, dann längere Spanne gewinnt
        kandidaten.sort(key=lambda pf: (-pf[0], -(pf[1].ende - pf[1].start), pf[1].start))
        belegt: list[tuple[int, int]] = []
        treffer: list[Treffer] = []

        def hinzufuegen(s, e, typ, quelle, score):
            belegt.append((s, e))
            treffer.append(Treffer(s, e, typ, quelle, score, text[s:e]))

        for _prio, f in kandidaten:
            if not _ueberlappt(f.start, f.ende, belegt):
                hinzufuegen(f.start, f.ende, f.typ, f.quelle, f.score)
            elif f.typ in ZUSCHNEIDBAR and f.quelle != "Immer-Liste":
                for s, e in _abziehen(f.start, f.ende, belegt):
                    r = _saeubern(text, s, e)
                    if r and re.match(r"[A-ZÄÖÜ]", text[r[0]]):
                        hinzufuegen(r[0], r[1], f.typ, f.quelle + " (gekürzt)", f.score)

        # 4) Wiederholungen: jeder gefundene Wert wird überall im Text ersetzt
        werte: dict[str, tuple[str, str]] = {}
        for t in sorted(treffer, key=lambda t: t.start):
            werte.setdefault(normalisiere(t.typ, t.original), (t.typ, t.original))
        for _norm, (typ, wert) in werte.items():
            for m in _flex_muster(wert).finditer(text):
                if not _ueberlappt(m.start(), m.end(), belegt) and not in_nie_zone(*m.span()):
                    hinzufuegen(m.start(), m.end(), typ, "Wiederholung", 1.0)

        # 5) Teilwerte: Vor-/Nachname allein („Herr Roskoth“), Ort ohne PLZ, Straße ohne Nummer
        teil_von: dict[str, tuple[str, str, str, str]] = {}  # norm(teil) -> (eltern, art, typ, text)
        for norm, (typ, wert) in werte.items():
            for teil_wert, art in self._teile(typ, wert):
                n = normalisiere(typ, teil_wert)
                if n in teil_von or n in nie_norm or len(teil_wert) < 3:
                    continue
                if n in werte and werte[n][0] != typ and not (
                    werte[n][0] == "ORT" and typ in ("PLZ_ORT", "ADRESSE")
                ):
                    continue  # gleichlautender Wert anderen Typs behält eigenen Platzhalter
                if n in werte and len(self._teile(typ, werte[n][1])) > 0:
                    continue  # ist selbst ein vollständiger mehrteiliger Wert
                teil_von[n] = (norm, art, typ, teil_wert)
        for n, (eltern, art, typ, teil_wert) in teil_von.items():
            for m in _flex_muster(teil_wert).finditer(text):
                if not _ueberlappt(m.start(), m.end(), belegt) and not in_nie_zone(*m.span()):
                    hinzufuegen(m.start(), m.end(), typ, "Teilwert", 1.0)

        # 6) Platzhalter vergeben (Nummerierung nach erstem Auftreten)
        treffer.sort(key=lambda t: t.start)
        zaehler: dict[str, int] = {}
        platzhalter_von: dict[str, str] = {}
        zuordnung: dict[str, str] = {}
        # zuerst vollständige Werte …
        for t in treffer:
            n = normalisiere(t.typ, t.original)
            if n in teil_von:
                continue
            if n not in platzhalter_von:
                zaehler[t.typ] = zaehler.get(t.typ, 0) + 1
                ph = f"[{t.typ}_{zaehler[t.typ]}]"
                platzhalter_von[n] = ph
                zuordnung[ph] = re.sub(r"\s+", " ", t.original).strip()
            t.platzhalter = platzhalter_von[n]
        # … dann Teilwerte, abgeleitet vom Platzhalter des vollständigen Werts
        for t in treffer:
            if t.platzhalter:
                continue
            n = normalisiere(t.typ, t.original)
            eltern, art, _typ, _tw = teil_von[n]
            ph = platzhalter_von[eltern][:-1] + f"_{art}]"
            platzhalter_von.setdefault(n, ph)
            zuordnung.setdefault(ph, re.sub(r"\s+", " ", t.original).strip())
            t.platzhalter = ph
            t.teil = art

        # 7) Text zusammensetzen
        teile, pos = [], 0
        for t in treffer:
            teile.append(text[pos:t.start])
            teile.append(t.platzhalter)
            pos = t.ende
        teile.append(text[pos:])
        text_anonym = "".join(teile)

        self._letzte_treffer = treffer
        hinweise = self._hinweise(text, funde, belegt)
        return Ergebnis(text, text_anonym, treffer, zuordnung, hinweise)

    # ------------------------------------------------------------------
    @staticmethod
    def _teile(typ: str, wert: str) -> list[tuple[str, str]]:
        """Teilwerte, die auch einzeln im Text vorkommen können."""
        if typ == "PERSON":
            if "," in wert:  # „Müller, Max“
                nach, _, vor = wert.partition(",")
                nach_t, vor_t = re.findall(NAMEWORT, nach), re.findall(NAMEWORT, vor)
                return ([(nach_t[-1], "NACHNAME")] if nach_t else []) + (
                    [(vor_t[0], "VORNAME")] if vor_t else []
                )
            ohne_partikel = re.sub(rf"(?<!\w){PARTIKEL}(?!\w)", " ", wert)
            woerter = [
                w for i, w in enumerate(ohne_partikel.split())
                if re.fullmatch(NAMEWORT, w) or (i == 0 and re.fullmatch(r"l[a-zäöüß]+", w))
            ]
            if len(woerter) < 2:
                return []
            return [(woerter[0], "VORNAME"), (woerter[-1], "NACHNAME")]
        if typ == "PLZ_ORT":
            m = re.match(r"(?:D-)?\d{5}\s+(.+)", wert.strip())
            return [(m.group(1).strip(), "ORT")] if m else []
        if typ == "ADRESSE":
            m = re.match(r"(.+?)\s*\d", wert.strip())
            return [(m.group(1).strip(), "STRASSE")] if m and len(m.group(1).strip()) >= 5 else []
        return []

    def _hinweise(self, text: str, funde: list[Fund], belegt) -> list[Hinweis]:
        """Mögliche Übersehene: nicht anonymisierte Organisationen, Zahlen, Daten, E-Mail-Reste."""
        hinweise: list[Hinweis] = []
        gesehen: set[tuple[int, int]] = set()

        def melden(s, e, art):
            if (s, e) in gesehen or _ueberlappt(s, e, belegt):
                return
            gesehen.add((s, e))
            hinweise.append(Hinweis(s, e, art, text[s:e]))

        for f in funde:
            if f.typ in HINWEIS_TYPEN and f.typ not in self.aktiv:
                melden(f.start, f.ende, "Organisation (nicht anonymisiert)")
        for m in re.finditer(r"\d(?:[\d \t./\-]*\d)?", text):
            if len(re.sub(r"\D", "", m.group())) >= 5 and not re.fullmatch(
                r"\d{1,2}\.\d{1,2}\.\d{2,4}", m.group()
            ):
                melden(m.start(), m.end(), "Zahlenfolge")
        for m in re.finditer(r"(?<!\d)\d{1,2}\.[ \t]?\d{1,2}\.[ \t]?(?:\d{4}|\d{2})(?!\d)", text):
            melden(m.start(), m.end(), "Datum (evtl. Geburtsdatum?)")
        for m in re.finditer(r"\S*@\S*", text):
            melden(m.start(), m.end(), "@-Zeichen")
        for m in re.finditer(r"(?<!\w)(?:Herrn?|Frau)\s+([A-ZÄÖÜ]\S+)", text):
            melden(m.start(1), m.end(1), "Wort nach Anrede")
        # Wort direkt vor einem Namen (fehlender Vorname, OCR-Fehler wie „lan“ statt „Ian“)
        for bs, _be in belegt:
            m = re.search(r"(?<![\w-])([A-ZÄÖÜIl1][\wäöüß-]*)[ \t]+$", text[max(0, bs - 40):bs])
            if not m:
                continue
            wort = m.group(1)
            if wort in NICHT_NAME or wort.lower() in {"herr", "herrn", "frau", "dr.", "prof."}:
                continue
            ws = max(0, bs - 40) + m.start(1)
            if any(t.start == bs and t.typ == "PERSON" for t in self._letzte_treffer):
                melden(ws, ws + len(wort), "Wort vor Namen (Vorname/OCR-Fehler?)")
        hinweise.sort(key=lambda h: h.start)
        return hinweise
