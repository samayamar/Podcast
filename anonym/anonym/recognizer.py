"""Eigene Presidio-Recognizer für deutsche Formate (rein regelbasiert, offline).

Jeder Recognizer liefert nur die Spanne einer Regex-Gruppe zurück, damit Kontextwörter
(„geb. am“, „Herrn“, „Az.:“ …) nicht mit anonymisiert werden.
"""

from __future__ import annotations

import re
from typing import Callable, Iterable, Optional

from presidio_analyzer import EntityRecognizer, RecognizerResult

# Prüffunktion: (text, start, ende) -> None (verwerfen) | (start, ende) (ggf. gekürzt)
Pruefung = Callable[[str, int, int], Optional[tuple[int, int]]]


class RegexRecognizer(EntityRecognizer):
    """Regex-Recognizer, der eine bestimmte Gruppe als Treffer meldet."""

    def __init__(
        self,
        entitaet: str,
        muster: Iterable[str],
        score: float = 0.9,
        gruppe: int | str = 1,
        flags: int = 0,
        pruefung: Pruefung | None = None,
        name: str | None = None,
    ):
        self.entitaet = entitaet
        self.regexe = [re.compile(m, flags) for m in muster]
        self.score = score
        self.gruppe = gruppe
        self.pruefung = pruefung
        super().__init__(
            supported_entities=[entitaet],
            name=name or f"Regel_{entitaet}",
            supported_language="de",
        )

    def load(self) -> None:  # nichts zu laden
        pass

    def analyze(self, text, entities, nlp_artifacts=None):  # noqa: D401
        if entities and self.entitaet not in entities:
            return []
        ergebnisse = []
        for rx in self.regexe:
            for m in rx.finditer(text):
                if m.group(self.gruppe) is None:
                    continue
                s, e = m.span(self.gruppe)
                while e > s and text[e - 1].isspace():
                    e -= 1
                while s < e and text[s].isspace():
                    s += 1
                if s == e:
                    continue
                if self.pruefung:
                    r = self.pruefung(text, s, e)
                    if r is None:
                        continue
                    s, e = r
                    if s >= e:
                        continue
                ergebnisse.append(
                    RecognizerResult(
                        entity_type=self.entitaet,
                        start=s,
                        end=e,
                        score=self.score,
                        recognition_metadata={
                            RecognizerResult.RECOGNIZER_NAME_KEY: self.name,
                            RecognizerResult.RECOGNIZER_IDENTIFIER_KEY: self.id,
                        },
                    )
                )
        return ergebnisse


# ---------------------------------------------------------------------------
# Prüfsummen
# ---------------------------------------------------------------------------

def iban_gueltig(wert: str) -> bool:
    s = re.sub(r"\s", "", wert).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s):
        return False
    umgestellt = s[4:] + s[:4]
    zahl = "".join(str(int(c, 36)) for c in umgestellt)
    return int(zahl) % 97 == 1


def steuer_id_pruefziffer(zehn_ziffern: str) -> int:
    """Prüfziffer der Steuer-Identifikationsnummer (ISO 7064, MOD 11,10)."""
    produkt = 10
    for z in zehn_ziffern:
        summe = (int(z) + produkt) % 10
        if summe == 0:
            summe = 10
        produkt = (summe * 2) % 11
    p = 11 - produkt
    return 0 if p == 10 else p


def steuer_id_gueltig(wert: str) -> bool:
    z = re.sub(r"\D", "", wert)
    return len(z) == 11 and z[0] != "0" and steuer_id_pruefziffer(z[:10]) == int(z[10])


def sv_pruefziffer(bereich: str, geburt: str, buchstabe: str, serie: str) -> int:
    """Prüfziffer der Rentenversicherungsnummer."""
    ziffern = bereich + geburt + f"{ord(buchstabe.upper()) - 64:02d}" + serie
    gewichte = [2, 1, 2, 5, 7, 1, 2, 1, 2, 1, 2, 1]
    summe = 0
    for z, g in zip(ziffern, gewichte):
        p = int(z) * g
        summe += p // 10 + p % 10
    return summe % 10


# ---------------------------------------------------------------------------
# Bausteine
# ---------------------------------------------------------------------------

GROSS = "A-ZÄÖÜ"
KLEIN = "a-zäöüß"
NAMEWORT = rf"[{GROSS}][{KLEIN}]+(?:-[{GROSS}][{KLEIN}]+)*"
PARTIKEL = r"(?:von und zu|von der|van der|von|van|de|zu|vom)"
NAME = rf"{NAMEWORT}(?:[ \t]+(?:{PARTIKEL}[ \t]+)?{NAMEWORT}){{0,3}}"
# OCR verwechselt großes I oft mit kleinem l („lan“ statt „Ian“): ein solches Wort wird nur
# akzeptiert, wenn direkt danach ein regulärer, großgeschriebener Name folgt.
NAME_OCR = rf"(?:l[{KLEIN}]{{1,12}}[ \t]+)?{NAME}"
TITEL = r"(?:(?:Dr|Prof|Dipl\.-[A-Za-z]+|Mag)\.(?:[ \t]*(?:med|jur|rer\.[ \t]?nat|phil|h\.[ \t]?c|dent|vet)\.)*[ \t]*)"

# Großgeschriebene Wörter, die nicht Teil eines Namens sind (am Ende abschneiden)
NICHT_NAME = {
    "Ihre", "Ihr", "Ihren", "Ihrem", "Ihrer", "Sie", "Wir", "Ich", "Er", "Es", "Der", "Die",
    "Das", "Den", "Dem", "Des", "Und", "Oder", "Mit", "Von", "Bei", "Im", "In", "Am", "An",
    "Zu", "Zur", "Zum", "Nach", "Für", "Auf", "Aus", "Hat", "Ist", "Wird", "Hiermit",
    "Betreff", "Telefon", "Tel", "Fax", "Mail", "E-Mail", "Email", "IBAN", "BIC", "Datum",
    "Geburtsdatum", "Anschrift", "Adresse", "Straße", "Steuer-ID", "Wohnhaft", "Geboren",
    "Mobil", "Handy", "Aktenzeichen", "Bank", "Konto", "Kontoinhaber", "Seite", "Unterschrift",
    "Bitte", "Vielen", "Dank", "Sehr", "Geehrte", "Geehrter", "Herr", "Herrn", "Frau",
}


def name_kuerzen(text: str, s: int, e: int) -> Optional[tuple[int, int]]:
    """Schneidet Nicht-Namen-Wörter am Ende ab; verwirft leere Treffer."""
    teil = text[s:e]
    woerter = list(re.finditer(r"\S+", teil))
    while woerter and woerter[-1].group().strip(",.;:") in NICHT_NAME:
        woerter.pop()
    while woerter and woerter[0].group().strip(",.;:") in NICHT_NAME:
        woerter.pop(0)
    if not woerter:
        return None
    neu_s = s + woerter[0].start()
    neu_e = s + woerter[-1].end()
    if len(re.sub(r"\W", "", text[neu_s:neu_e])) < 2:
        return None
    return neu_s, neu_e


def _mit_ziffer(text, s, e):
    while e > s and text[e - 1] in ".-/":
        e -= 1  # Satzende-Punkt o. Ä. nicht mitnehmen
    return (s, e) if re.search(r"\d", text[s:e]) else None


# ---------------------------------------------------------------------------
# OCR-Toleranz: Tesseract liest Ziffern gelegentlich als Buchstaben (0→O, 1→l/I).
# In Zahlenformaten werden diese Buchstaben daher als Ziffern akzeptiert, solange
# mindestens 75 % der Zeichen echte Ziffern sind.
# ---------------------------------------------------------------------------

OCR_ZIFFER = r"[\dOoIl]"
OCR_TABELLE = str.maketrans("OoIl", "0011")


def ocr(muster: str) -> str:
    """Ersetzt im Muster jedes \\d durch eine OCR-tolerante Ziffernklasse
    (innerhalb von [...] durch \\dOoIl, außerhalb durch [\\dOoIl])."""
    aus, i, in_klasse = [], 0, False
    while i < len(muster):
        c = muster[i]
        if c == "\\" and i + 1 < len(muster):
            paar = muster[i:i + 2]
            if paar == r"\d":
                aus.append(r"\dOoIl" if in_klasse else OCR_ZIFFER)
            else:
                aus.append(paar)
            i += 2
            continue
        if c == "[" and not in_klasse:
            in_klasse = True
        elif c == "]" and in_klasse:
            in_klasse = False
        aus.append(c)
        i += 1
    return "".join(aus)


def _ziffernanteil_ok(teil: str) -> bool:
    echt = sum(c.isdigit() for c in teil)
    falsch = sum(c in "OoIl" for c in teil)
    return echt > 0 and echt >= 0.75 * (echt + falsch)


def ocr_pruefung(weiter: Pruefung | None = None) -> Pruefung:
    def pruefen(text, s, e):
        # Folgt direkt ein Buchstabe, hat das Muster den Anfang eines Wortes geschluckt
        # („0711 556677 lautet“ → „… l“): letzten Teil wieder abschneiden.
        while e < len(text) and text[e].isalpha():
            m = re.search(r"[ \t\-/][^ \t\-/]*$", text[s:e])
            if not m:
                return None
            e = s + m.start()
        while e > s and text[e - 1] in " \t-/":
            e -= 1
        if s >= e or not _ziffernanteil_ok(text[s:e]):
            return None
        return weiter(text, s, e) if weiter else (s, e)
    return pruefen


IBAN_KONTEXT = re.compile(r"(?i:iban|konto)")


def _iban_pruefung(text, s, e):
    wert = text[s:e]
    if iban_gueltig(wert) or iban_gueltig(wert[:2] + wert[2:].translate(OCR_TABELLE)):
        return s, e
    # Prüfsumme falsch (z. B. OCR-Zifferfehler): mit Kontextwort trotzdem anonymisieren
    if IBAN_KONTEXT.search(text[max(0, s - 25):s]):
        return s, e
    return None


def _plz_pruefung(text, s, e):
    plz = re.match(r"(?:D-)?(\S{5})", text[s:e]).group(1)
    if not _ziffernanteil_ok(plz) or not plz[0].isdigit() and plz[0] not in "Oo":
        return None
    return name_kuerzen(text, s, e)


STEUER_KONTEXT = re.compile(
    r"(?i:steuer[\s\-]*(?:id|identifikationsnummer)|identifikationsnummer|id[\s\-]*nr|\bidnr|\btin\b)"
)


def _steuer_id_pruefung(text, s, e):
    if steuer_id_gueltig(text[s:e].translate(OCR_TABELLE)):
        return s, e
    # Ohne gültige Prüfziffer (z. B. OCR-Fehler) nur mit Kontextwort davor
    if STEUER_KONTEXT.search(text[max(0, s - 60):s]):
        return s, e
    return None


def _telefon_pruefung(text, s, e):
    ziffern = re.sub(r"\D", "", text[s:e].translate(OCR_TABELLE))
    if not 6 <= len(ziffern) <= 16:
        return None
    return s, e


# ---------------------------------------------------------------------------
# Muster
# ---------------------------------------------------------------------------

DATUM = (
    r"\d{1,2}\.[ \t]?\d{1,2}\.[ \t]?(?:\d{4}|\d{2})(?!\d)"
    r"|\d{1,2}\.[ \t]?(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|"
    r"November|Dezember|Jan|Feb|Mär|Mrz|Apr|Jun|Jul|Aug|Sept|Sep|Okt|Nov|Dez)\.?[ \t]\d{4}"
    r"|\d{4}-\d{2}-\d{2}"
)

STRASSEN_ENDUNG = (
    r"straße|strasse|str\.|weg|gasse|platz|allee|ring|damm|ufer|chaussee|steig|pfad|markt|"
    r"hof|berg|graben|kamp|stieg|wall|zeile|park|garten|gärten|anger|feld|winkel|steg|"
    r"promenade|brücke|höhe|grund|straße|tor|kai|deich|wiese|siedlung|hang|rain|aue|redder|twiete"
)
HAUSNUMMER = r"\d{1,4}(?:[ \t]?[a-zA-Z](?![\wäöüß]))?(?:[ \t]?[-/][ \t]?\d{1,4}(?!\d)[a-zA-Z]?)?(?![\d.,]\d)"

ORTSNAME = (
    rf"{NAMEWORT}"
    rf"(?:[ \t](?:am|an[ \t]der|ob[ \t]der|vorm|vor[ \t]der|im|in[ \t]der|bei|unter)[ \t]{NAMEWORT}"
    rf"|[ \t]\({NAMEWORT}\)|[ \t]/[ \t]?{NAMEWORT}|[ \t]{NAMEWORT})?"
)

GRUSS = (
    r"(?:[Mm]it[ \t]+(?:freundlichen|besten|herzlichen|kollegialen)[ \t]+Grü(?:ß|ss)en"
    r"|(?:[Ff]reundliche|[Vv]iele|[Bb]este|[Hh]erzliche|[Ll]iebe)[ \t]+Grü(?:ß|ss)e|[Hh]ochachtungsvoll"
    r"|i\.[ \t]?A\.|i\.[ \t]?V\.|gez\.)"
)

FELD_PERSON = (
    r"Name|Vorname|Nachname|Familienname|Geburtsname|Vor-[ \t]und[ \t]Nachname|Mandant(?:in)?|"
    r"Kläger(?:in)?|Beklagte[rn]?|Antragsteller(?:in)?|Antragsgegner(?:in)?|Versicherte[rn]?|"
    r"Patient(?:in)?|Schuldner(?:in)?|Gläubiger(?:in)?|Kontoinhaber(?:in)?|Empfänger(?:in)?|"
    r"Absender(?:in)?|Ansprechpartner(?:in)?|Sachbearbeiter(?:in)?|Unterzeichner(?:in)?|"
    r"Ehegatte|Ehefrau|Ehemann|Kind|Vater|Mutter|Betreuer(?:in)?|Vermieter(?:in)?|Mieter(?:in)?|"
    r"Arbeitnehmer(?:in)?|Arbeitgeber(?:in)?|Zeuge|Zeugin|Erblasser(?:in)?|Erbe|Erbin"
)

KENNNUMMER_KONTEXT = (
    r"Kundennummer|Kunden-Nr\.?|Kd\.-?Nr\.?|Vertragsnummer|Vertrags-Nr\.?|Versicherungsnummer|"
    r"Versicherungsschein(?:nummer)?|Policennummer|Mitgliedsnummer|Mitglieds-Nr\.?|Fallnummer|"
    r"Rechnungsnummer|Rechnungs-Nr\.?|Personalnummer|Patientennummer|Steuernummer|St\.-?Nr\.?|"
    r"Kontonummer|Konto-Nr\.?|Ausweisnummer|Personalausweisnummer|Reisepassnummer|Pass-Nr\.?|"
    r"Krankenversichertennummer|Versichertennummer|Führerscheinnummer|Kennzeichen|Referenz(?:nummer)?"
)

AKTENZEICHEN_KONTEXT = (
    r"Az\.?|Aktenzeichen|Geschäftszeichen|Gesch\.-?Z(?:eichen|\.)?|Gz\.?|Unser[ \t]Zeichen|"
    r"Ihr[ \t]Zeichen|Unser[ \t]Az\.?|Ihr[ \t]Az\.?|Vorgangsnummer|Vorgangs-Nr\.?|Bearbeitungsnummer"
)
# Nach „Kontextwort:“ der Rest der Zeile bis zu einem natürlichen Ende (robust gegen
# OCR-Fehler wie „68 © 9941/18“)
ZEILENREST = r"[ \t]*:[ \t]*([^\n]{1,40}?)(?=[ \t]*(?:\n|\Z|[,;][ \t]|[ \t](?:vom|v\.|bzw\.|und|oder)[ \t]|[ \t]\())"
# Token eines Aktenzeichens: enthält eine Ziffer oder ist eine kurze Registerabkürzung (O, Js, BvR …)
AZ_TOKEN = r"(?:(?=[A-Za-z0-9ÄÖÜäöü./\-]*\d)[A-Za-z0-9ÄÖÜäöü][A-Za-z0-9ÄÖÜäöü./\-]*|[A-Z][A-Za-z]{0,3}|\([A-Za-z]{1,4}\)|[IVXL]{1,6})"


def erzeuge_recognizer() -> list[EntityRecognizer]:
    R = RegexRecognizer
    return [
        R("EMAIL", [r"(?<![\w.+-])([\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,})(?![\w-])"], 0.99),
        R(
            "IBAN",
            [
                r"(?<![A-Za-z0-9])([A-Z]{2}\d{2}(?:[ \t]?[A-Z0-9]{4}){2,7}(?:[ \t]?[A-Z0-9]{1,3})?)(?![A-Za-z0-9])",
            ],
            0.99,
            pruefung=_iban_pruefung,
        ),
        # Deutsche IBAN ist so spezifisch (DE + 20 Ziffern), dass sie auch ohne gültige
        # Prüfsumme anonymisiert wird – ein einzelner OCR-Zifferfehler darf sie nicht durchlassen.
        R(
            "IBAN",
            [ocr(r"(?<![A-Za-z0-9])(DE\d{2}(?:[ \t]?\d){18})(?!\d)")],
            0.98,
            pruefung=ocr_pruefung(),
            name="Regel_IBAN_DE",
        ),
        R(
            "STEUER_ID",
            [ocr(r"(?<![\d.,/])([1-9Il]\d[ \t]?\d{3}[ \t]?\d{3}[ \t]?\d{3})(?![\d.,/]\d|\d)")],
            0.95,
            pruefung=ocr_pruefung(_steuer_id_pruefung),
        ),
        R(
            "SV_NUMMER",
            [ocr(r"(?<![\w])(\d{2}[ \t]?[0-3OIl]\d[01OIl]\d\d{2}[ \t]?[A-Z][ \t]?\d{2}[ \t]?\d)(?!\w)")],
            0.95,
            pruefung=ocr_pruefung(),
        ),
        R(
            "GEBURTSDATUM",
            [
                rf"(?:(?i:geb(?:oren)?\.?(?:[ \t]+am)?|geburtsdatum|geb\.-?datum|geburtstag)|\*)[ \t]*:?\s*({ocr(DATUM)})",
            ],
            0.95,
            pruefung=ocr_pruefung(),
        ),
        R(
            "AKTENZEICHEN",
            [
                # Gerichtliche Aktenzeichen: „12 O 345/23“, „123 Js 456/24“, „XII ZR 23/20“
                r"(?<![\w/])((?:[IVXL]{1,6}|\d{1,4})[ \t]?[A-Z][A-Za-z]{0,3}(?:[ \t]?\([A-Za-z]{1,4}\))?"
                r"[ \t]?\d{1,6}/\d{2,4})(?![\w/])",
                # Mit Kontextwort: „Az.: …“, „Geschäftszeichen: …“
                rf"(?<!\w)(?:{AKTENZEICHEN_KONTEXT})[ \t]*:?[ \t]*({AZ_TOKEN}(?:[ \t]{AZ_TOKEN}){{0,4}})",
                rf"(?<!\w)(?:{AKTENZEICHEN_KONTEXT}){ZEILENREST}",
            ],
            0.9,
            pruefung=_mit_ziffer,
        ),
        R(
            "KENNNUMMER",
            [
                rf"(?<!\w)(?:{KENNNUMMER_KONTEXT})[ \t]*:?[ \t]*({AZ_TOKEN}(?:[ \t]{AZ_TOKEN}){{0,4}})",
                rf"(?<!\w)(?:{KENNNUMMER_KONTEXT}){ZEILENREST}",
            ],
            0.9,
            pruefung=_mit_ziffer,
        ),
        R(
            "TELEFON",
            [
                ocr(r"(?<![\w+(/])((?:\+\d{2}[ \t]?(?:\([0O]\)[ \t]?)?|\([0O]\d{2,5}\)[ \t]?|0|O(?=\d))\d(?:[ \t\-/]?\d){4,14})(?!\d)"),
            ],
            0.85,
            pruefung=ocr_pruefung(_telefon_pruefung),
        ),
        R(
            "ADRESSE",
            [
                # Ein Wort mit Straßenendung: „Drubinstraße 47-26“, „Moritz-Hoffmann-Gasse 9“
                rf"(?<![\w-])([{GROSS}][\w\-äöüß]*?(?i:{STRASSEN_ENDUNG})[ \t]*{HAUSNUMMER})",
                # Mehrere Wörter mit eigener Endung: „Neue Straße 5“, „Berliner Allee 12“
                rf"(?<![\w-])((?:{NAMEWORT}[ \t]){{1,3}}(?:Straße|Strasse|Str\.|Weg|Gasse|Platz|Allee|Ring|Damm|Ufer|Chaussee|Markt|Steig|Pfad)[ \t]*{HAUSNUMMER})",
                # Mit Präposition: „Am Mühlbach 3“, „Unter den Linden 5“
                rf"(?<![\w-])((?:Am|An[ \t]der|An[ \t]den|An[ \t]dem|Auf[ \t]der|Auf[ \t]dem|Auf[ \t]den|Im|In[ \t]der|In[ \t]den|Zum|Zur|Unter[ \t]den|Hinter[ \t]der|Hinter[ \t]dem|Vor[ \t]dem|Bei[ \t]der|Über[ \t]der)[ \t]{NAMEWORT}(?:[ \t]{NAMEWORT})?[ \t]+{HAUSNUMMER})",
            ],
            0.9,
        ),
        R(
            "PLZ_ORT",
            [rf"(?<![\w/.,-])((?:D-)?{OCR_ZIFFER}{{5}}[ \t]+{ORTSNAME})"],
            0.9,
            pruefung=_plz_pruefung,
        ),
        R(
            "PERSON",
            [
                # Anrede: „Herrn Franz Roskoth“, „Frau Dr. Rust“
                rf"(?<!\w)(?:Herrn?|Frau|Hr\.|Fr\.)\s+{TITEL}*({NAME_OCR})",
                # Titel: „Dr. Müller“
                rf"(?<![\w-])(?:Dr|Prof)\.(?:[ \t]*(?:med|jur|rer\.[ \t]?nat|phil|h\.[ \t]?c|dent|vet)\.)*[ \t]*({NAME})",
                # Feld: „Name: Müller, Max“
                rf"^[ \t]*(?i:{FELD_PERSON})[ \t]*:[ \t]*{TITEL}*({NAME_OCR}(?:,[ \t]*{NAME})?)",
                # Unterschrift nach Grußformel
                rf"{GRUSS}[ \t]*,?[ \t]*\n(?:[ \t]*\n)*[ \t]*{TITEL}*({NAME_OCR})[ \t]*$",
            ],
            0.9,
            flags=re.M,
            pruefung=name_kuerzen,
            name="Regel_PERSON",
        ),
    ]
