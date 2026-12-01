"""Erkennung personenbezogener Daten mit Presidio + spaCy (de_core_news_lg), komplett lokal."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .recognizer import NICHT_NAME, erzeuge_recognizer

SPACY_MODELL = "de_core_news_lg"

# Typen, die anonymisiert werden (in dieser Reihenfolge im Bericht)
TYPEN = [
    "PERSON", "ADRESSE", "PLZ_ORT", "ORT", "GEBURTSDATUM", "TELEFON", "EMAIL", "IBAN",
    "STEUER_ID", "SV_NUMMER", "AKTENZEICHEN", "KENNNUMMER", "BEGRIFF",
]
# Nur als Prüfhinweis gemeldet, nicht anonymisiert (außer auf Wunsch)
HINWEIS_TYPEN = ["ORGANISATION"]

# Bei Überlappung gewinnt der Typ mit höherer Priorität (spezifische Regeln vor NER)
PRIORITAET = {
    "BEGRIFF": 100, "IBAN": 95, "EMAIL": 90, "STEUER_ID": 88, "SV_NUMMER": 88,
    "GEBURTSDATUM": 85, "AKTENZEICHEN": 80, "KENNNUMMER": 78, "TELEFON": 70,
    "ADRESSE": 65, "PLZ_ORT": 62, "PERSON": 50, "ORT": 40, "ORGANISATION": 30,
}

# Wörter, die spaCy in Briefen gern fälschlich als Person/Ort markiert
NER_STOPPWOERTER = {w.casefold() for w in NICHT_NAME} | {
    s.casefold() for s in [
        "Sehr geehrte", "Sehr geehrter", "Mit freundlichen Grüßen", "Telefon", "Telefax",
        "E-Mail", "IBAN", "BIC", "Steuer-ID", "Betreff", "Anlage", "Anlagen", "Deutschland",
        "Bundesrepublik Deutschland", "Sozialversicherungsnummer", "Geburtsdatum", "Aktenzeichen",
        "Seite", "Datum", "Unterschrift", "Mfg", "Grüßen", "Euro", "EUR",
    ]
}


@dataclass
class Fund:
    start: int
    ende: int
    typ: str
    quelle: str
    score: float
    text: str = field(default="", repr=False)


class ModellFehlt(RuntimeError):
    pass


def _pruefe_modell(name: str) -> None:
    import spacy.util

    if not spacy.util.is_package(name):
        # Bewusst kein automatischer Download – das Tool arbeitet zur Laufzeit offline.
        raise ModellFehlt(
            f"Das spaCy-Modell '{name}' ist nicht installiert.\n"
            f"Einmalig (mit Internet) installieren:  python -m spacy download {name}"
        )


class Erkenner:
    """Kapselt die Presidio-AnalyzerEngine mit deutschem spaCy-Modell und eigenen Regeln."""

    def __init__(self, modell: str = SPACY_MODELL):
        _pruefe_modell(modell)
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        from presidio_analyzer.predefined_recognizers import SpacyRecognizer

        konfig = {
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "de", "model_name": modell}],
            "ner_model_configuration": {
                "model_to_presidio_entity_mapping": {
                    "PER": "PERSON", "LOC": "ORT", "ORG": "ORGANISATION",
                },
                "labels_to_ignore": ["MISC"],
                "low_confidence_score_multiplier": 1.0,
                "low_score_entity_names": [],
            },
        }
        nlp_engine = NlpEngineProvider(nlp_configuration=konfig).create_engine()
        # Eigene Registry: nur unsere Recognizer, keine vordefinierten (die z. B. tldextract
        # verwenden, das versuchen könnte, Daten aus dem Netz zu laden).
        registry = RecognizerRegistry(supported_languages=["de"])
        registry.add_recognizer(
            SpacyRecognizer(
                supported_language="de",
                supported_entities=["PERSON", "ORT", "ORGANISATION"],
            )
        )
        for r in erzeuge_recognizer():
            registry.add_recognizer(r)
        self.analyzer = AnalyzerEngine(
            registry=registry, nlp_engine=nlp_engine, supported_languages=["de"]
        )

    def finde(self, text: str) -> list[Fund]:
        entitaeten = [t for t in TYPEN if t != "BEGRIFF"] + HINWEIS_TYPEN
        ergebnisse = self.analyzer.analyze(
            text=text, language="de", entities=entitaeten, score_threshold=0.3
        )
        funde: list[Fund] = []
        for r in ergebnisse:
            quelle = (r.recognition_metadata or {}).get("recognizer_name", "?")
            if quelle == "SpacyRecognizer":
                funde.extend(_ner_aufbereiten(text, r.start, r.end, r.entity_type, r.score))
            else:
                funde.append(Fund(r.start, r.end, r.entity_type, quelle, r.score))
        for f in funde:
            f.text = text[f.start:f.ende]
        return funde


def _ner_aufbereiten(text: str, s: int, e: int, typ: str, score: float) -> list[Fund]:
    """spaCy-Treffer an Zeilenumbrüchen teilen, Satzzeichen abschneiden, Unsinn verwerfen."""
    funde = []
    for m in re.finditer(r"[^\n]+", text[s:e]):
        ts, te = s + m.start(), s + m.end()
        teil = text[ts:te]
        links = len(teil) - len(teil.lstrip(" \t,.;:()\"'„“-"))
        rechts = len(teil) - len(teil.rstrip(" \t,;:()\"'„“-"))
        ts, te = ts + links, te - rechts
        teil = text[ts:te]
        if typ == "PERSON":  # Anrede/Titel gehören nicht zum Namen
            anrede = re.match(r"(?:(?:Herrn?|Frau|Hr\.|Fr\.|Dr\.|Prof\.)\s+)+", teil)
            if anrede:
                ts += anrede.end()
                teil = text[ts:te]
        if len(re.sub(r"\W", "", teil)) < 2:
            continue
        if teil.casefold() in NER_STOPPWOERTER:
            continue
        if typ in ("PERSON", "ORT"):
            if not re.match(r"[A-ZÄÖÜ]", teil) or re.search(r"\d|@|:", teil):
                continue
        funde.append(Fund(ts, te, typ, "spaCy", score))
    return funde
