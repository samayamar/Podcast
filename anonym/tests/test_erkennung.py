"""Erkennung und Platzhalter auf Textebene (ohne OCR) – schnell und mit vielen Dokumenten."""

import pytest

from anonym.platzhalter import PLATZHALTER_RX, Anonymisierer
from conftest import enthaelt
from synthetisch import erzeuge_dokument


def zurueck(ergebnis):
    return PLATZHALTER_RX.sub(lambda m: ergebnis.zuordnung[m.group()], ergebnis.text_anonym)


@pytest.mark.parametrize("seed", range(60))
def test_synthetische_dokumente_vollstaendig(anonymisierer, seed):
    dok = erzeuge_dokument(seed)
    erg = anonymisierer.anonymisiere(dok.text)
    uebersehen = [(t, w) for t, w in dok.pii if enthaelt(erg.text_anonym, w)]
    assert not uebersehen, f"nicht anonymisiert: {uebersehen}"
    # Rückübersetzung ergibt exakt den Ausgangstext
    assert zurueck(erg) == dok.text


@pytest.mark.parametrize(
    "typ, satz, wert",
    [
        ("EMAIL", "Mail an anna.beispiel+test@mail-server.de bitte.", "anna.beispiel+test@mail-server.de"),
        ("IBAN", "IBAN: DE89 3704 0044 0532 0130 00 bei der Bank", "DE89 3704 0044 0532 0130 00"),
        ("IBAN", "IBAN DE89370400440532013000.", "DE89370400440532013000"),
        ("IBAN", "Konto AT61 1904 3002 3457 3201 in Wien", "AT61 1904 3002 3457 3201"),
        ("STEUER_ID", "Steuer-ID: 65 929 970 489", "65 929 970 489"),
        ("STEUER_ID", "Identifikationsnummer 65929970489", "65929970489"),
        ("SV_NUMMER", "SV-Nr. 65 170839 J 004 liegt vor.", "65 170839 J 004"),
        ("SV_NUMMER", "Rentenversicherungsnummer 65170839J004", "65170839J004"),
        ("TELEFON", "Tel.: 030 1234567", "030 1234567"),
        ("TELEFON", "Mobil +49 171 2345678", "+49 171 2345678"),
        ("TELEFON", "Telefon (08386) 756508", "(08386) 756508"),
        ("TELEFON", "Telefon +49 (0) 5851 781286", "+49 (0) 5851 781286"),
        ("TELEFON", "Fax 0221/987654-12", "0221/987654-12"),
        ("GEBURTSDATUM", "geb. 03.04.1975 in Kiel", "03.04.1975"),
        ("GEBURTSDATUM", "geboren am 3. Mai 1980", "3. Mai 1980"),
        ("GEBURTSDATUM", "Geburtsdatum: 1980-05-03", "1980-05-03"),
        ("GEBURTSDATUM", "Tom Beispiel (* 12.12.1999)", "12.12.1999"),
        ("ADRESSE", "wohnhaft in der Lindenstraße 12a in", "Lindenstraße 12a"),
        ("ADRESSE", "Anschrift: Berliner Allee 5-7", "Berliner Allee 5-7"),
        ("ADRESSE", "Büro Am Mühlbach 3 im Ort", "Am Mühlbach 3"),
        ("ADRESSE", "Hans-Böckler-Str. 22", "Hans-Böckler-Str. 22"),
        ("PLZ_ORT", "in 60311 Frankfurt am Main gelegen", "60311 Frankfurt am Main"),
        ("PLZ_ORT", "93047 Regensburg", "93047 Regensburg"),
        ("AKTENZEICHEN", "Az.: 12 O 345/23", "12 O 345/23"),
        ("AKTENZEICHEN", "im Verfahren 123 Js 4567/24 wurde", "123 Js 4567/24"),
        ("AKTENZEICHEN", "BGH, Urteil vom 1.2.2020 – XII ZR 23/20", "XII ZR 23/20"),
        ("AKTENZEICHEN", "Geschäftszeichen: II-4711/2024-B", "II-4711/2024-B"),
        ("KENNNUMMER", "Versicherungsnummer: VS 4711 0815", "VS 4711 0815"),
        ("PERSON", "Sehr geehrte Frau Dr. Wiebke Zimmermann-Ost,", "Wiebke Zimmermann-Ost"),
        ("PERSON", "Name: Kowalski, Jana", "Kowalski, Jana"),
        ("PERSON", "Mit freundlichen Grüßen\n\nTheodor Brinkmann", "Theodor Brinkmann"),
        # Typische OCR-Lesefehler (0→O, 1→l/I) dürfen die Erkennung nicht aushebeln
        ("IBAN", "die IBAN DEO4 1435 5589 8206 6080 36 (Kontoinhaber", "DEO4 1435 5589 8206 6080 36"),
        ("IBAN", "IBAN: DE89 3704 0044 0532 0130 01", "DE89 3704 0044 0532 0130 01"),
        ("TELEFON", "Tel.: O711 556677 lautet die Nummer", "O711 556677"),
        ("GEBURTSDATUM", "geb. am O3.04.l975 in Kiel", "O3.04.l975"),
        ("PLZ_ORT", "wohnhaft in O1067 Dresden", "O1067 Dresden"),
        ("STEUER_ID", "Steuer-ID: 65 929 97O 489.", "65 929 97O 489"),
        ("SV_NUMMER", "SV-Nummer 65 l70839 J 004", "65 l70839 J 004"),
        ("PERSON", "Herrn\n\nlan Jäntsch\nAm Hof 3", "lan Jäntsch"),
        ("AKTENZEICHEN", "Aktenzeichen: 68 © 9941/18\nKundennummer", "68 © 9941/18"),
        ("AKTENZEICHEN", "Az.: 12 O 345/23 vom 01.02.2024", "12 O 345/23"),
        ("PLZ_ORT", "John-Kobelt-Allee 68 - 88854 Norden", "88854 Norden"),
        ("ADRESSE", "John-Kobelt-Allee 68 - 88854 Norden", "John-Kobelt-Allee 68"),
    ],
)
def test_formate(anonymisierer, typ, satz, wert):
    erg = anonymisierer.anonymisiere(satz)
    passend = [t for t in erg.treffer if t.original == wert]
    assert passend, f"{wert!r} nicht erkannt; Treffer: {[(t.typ, t.original) for t in erg.treffer]}"
    assert passend[0].typ == typ
    assert zurueck(erg) == satz


def test_konsistente_platzhalter(anonymisierer):
    text = ("Herr Otto Brenneisen wohnt in der Kastanienweg 4. Otto Brenneisen ist erreichbar "
            "unter 0711 556677. Bitte rufen Sie Herrn Brenneisen unter 0711 556677 an. "
            "Frau Selma Quast kennt Otto Brenneisen.")
    erg = anonymisierer.anonymisiere(text)
    ph = {t.original: t.platzhalter for t in erg.treffer}
    assert ph["Otto Brenneisen"] == "[PERSON_1]"
    assert erg.text_anonym.count("[PERSON_1]") == 3
    assert ph["Brenneisen"] == "[PERSON_1_NACHNAME]"
    assert erg.text_anonym.count("[TELEFON_1]") == 2
    assert ph["Selma Quast"] == "[PERSON_2]"
    assert zurueck(erg) == text


def test_immer_und_nie_liste(erkenner):
    text = ("Projekt Morgenröte: Herr Ewald Pfannkuch arbeitet beim Amtsgericht Leipzig "
            "in 04107 Leipzig. Codename Morgenröte.")
    a = Anonymisierer(erkenner, immer=["Morgenröte", "Pfannkuch-Stiftung | STIFTUNG"],
                      nie=["Amtsgericht Leipzig", "Leipzig"])
    erg = a.anonymisiere(text)
    assert "Morgenröte" not in erg.text_anonym
    assert erg.text_anonym.count("[BEGRIFF_1]") == 2
    assert "Amtsgericht Leipzig" in erg.text_anonym
    assert "Ewald Pfannkuch" not in erg.text_anonym
    # PLZ + Ort ist ein eigener Wert („04107 Leipzig“) und wird weiterhin anonymisiert
    assert "04107" not in erg.text_anonym
    assert zurueck(erg) == text


def test_ohne_typ(erkenner):
    a = Anonymisierer(erkenner, ohne_typen={"TELEFON"})
    erg = a.anonymisiere("Herr Ewald Pfannkuch, Tel. 0711 556677")
    assert "0711 556677" in erg.text_anonym
    assert "Pfannkuch" not in erg.text_anonym


def test_keine_fehlalarme_bei_normalem_text(anonymisierer):
    text = ("Die Sitzung findet am 12.03.2026 um 14 Uhr statt. Bitte bringen Sie die "
            "Unterlagen mit. Der Betrag von 1.250,00 EUR ist bis Ende des Monats fällig.")
    erg = anonymisierer.anonymisiere(text)
    assert erg.text_anonym == text
    assert any(h.art.startswith("Datum") for h in erg.hinweise)
