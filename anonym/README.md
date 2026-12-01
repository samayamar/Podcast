# anonym – Bild-PDFs offline anonymisieren

Kommandozeilen-Tool für Linux (getestet für Zorin OS / Ubuntu):

1. **OCR**: eingescannte PDFs (ohne Textebene) → Text, mit OCRmyPDF/Tesseract (Deutsch).
   Absätze und Seitenumbrüche bleiben erhalten.
2. **Anonymisierung**: Presidio + spaCy (`de_core_news_lg`) + eigene Regeln für deutsche Formate.
   Derselbe Wert bekommt im ganzen Dokument denselben Platzhalter, z. B. `[PERSON_1]`.
3. **Prüfbericht**: alle Treffer mit Typ, Platzhalter und Kontext sowie Hinweise auf möglicherweise
   Übersehenes.
4. **Word-Export**: anonymisierter Text als `.docx`.
5. **Zuordnungstabelle**: Platzhalter → Originalwert, passwortgeschützt verschlüsselt, getrennt
   vom Word-Dokument.
6. **Rückübersetzung**: setzt die Originalwerte wieder in eine beliebige `.docx` ein, auch wenn
   die Datei inzwischen umformatiert wurde.

**Alles läuft lokal.** Zur Laufzeit gibt es keine Netzwerkzugriffe, keine Telemetrie und keine
Cloud. Das Programm sperrt beim Start sogar aktiv alle Internetverbindungen. Nur bei der
Installation wird einmalig aus dem Internet geladen: die Pakete und das Sprachmodell.

---

## Installation (Zorin OS)

### 1. Version prüfen

```bash
lsb_release -a        # Zorin OS 18 basiert auf Ubuntu 24.04, Zorin OS 17 auf Ubuntu 22.04
python3 --version     # benötigt: 3.11 oder neuer
```

### 2. Systempakete installieren

**Zorin OS 18** (Python 3.12 ist bereits vorhanden):

```bash
sudo apt update
sudo apt install -y python3-venv python3-dev \
    tesseract-ocr tesseract-ocr-deu ghostscript qpdf pngquant unpaper fonts-dejavu-core
```

**Zorin OS 17** (Python 3.10 ist zu alt, daher Python 3.12 aus dem deadsnakes-PPA):

```bash
sudo apt update
sudo apt install -y software-properties-common
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.12 python3.12-venv python3.12-dev \
    tesseract-ocr tesseract-ocr-deu ghostscript qpdf pngquant unpaper fonts-dejavu-core
```

Falls OCRmyPDF unter Zorin 17 meldet, die Tesseract-Version sei zu alt, installieren Sie
Tesseract 5 aus dem PPA der Tesseract-Paketbetreuer:

```bash
sudo add-apt-repository -y ppa:alex-p/tesseract-ocr5
sudo apt update && sudo apt install -y tesseract-ocr tesseract-ocr-deu
```

Prüfen, ob die deutsche Sprache vorhanden ist: `tesseract --list-langs` muss `deu` enthalten.

### 3. Programm einrichten (virtuelle Umgebung)

Im Ordner `anonym/` (dort, wo diese README liegt):

```bash
python3 -m venv .venv            # unter Zorin 17:  python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
python -m spacy download de_core_news_lg     # einmalig, ca. 550 MB
```

### 4. Testen (optional, empfohlen)

```bash
pytest
```

Die Tests erzeugen ausschließlich **synthetische** Dokumente mit erfundenen Daten (Faker, de_DE)
und laufen mit gesperrtem Netzwerk. Dauer: etwa eine Minute.

### 5. Bequem aufrufen (optional)

```bash
mkdir -p ~/.local/bin
ln -s "$PWD/.venv/bin/anonym" ~/.local/bin/anonym
```

Danach funktioniert `anonym …` in jedem Terminal, ohne vorher die venv zu aktivieren.
Unter Zorin ist `~/.local/bin` nach einer erneuten Anmeldung automatisch im `PATH`.

---

## Bedienung

### PDF anonymisieren

```bash
anonym konvertieren dokument.pdf
```

Sie werden nach einem Passwort gefragt (mindestens 8 Zeichen, zweimal eingeben). Es entstehen:

| Datei | Inhalt |
|---|---|
| `dokument_anonym.docx` | anonymisierter Text (Word) |
| `dokument_bericht.enc` | Prüfbericht, **verschlüsselt** (enthält Originaldaten) |
| `dokument_zuordnung.enc` | Zuordnungstabelle Platzhalter → Original, **verschlüsselt** |

Ganze Ordner verarbeiten (alle PDFs, mit `-r` auch Unterordner), Ausgabe in einen anderen Ordner:

```bash
anonym konvertieren eingang/ -o ausgang/
anonym konvertieren eingang/ -r -o ausgang/
```

Für alle Dateien eines Laufs gilt dasselbe Passwort. Jede PDF erhält ihre eigene Zuordnungsdatei.

### Prüfbericht ansehen

```bash
anonym anzeigen dokument_bericht.enc
anonym anzeigen dokument_bericht.enc | less       # zum Blättern
anonym anzeigen dokument_zuordnung.enc            # Zuordnungstabelle anzeigen
```

Der Bericht enthält:
- eine Übersicht je Typ,
- die Zuordnungstabelle,
- **jeden Treffer mit Kontext**, z. B. `…Herrn «Max Beispiel» Hauptstraße…`,
- **Prüfhinweise**: Stellen, die *nicht* anonymisiert wurden, aber verdächtig sind. Das sind
  lange Zahlenfolgen, Datumsangaben, Organisationen, Wörter direkt vor einem Namen (z. B. ein
  per OCR falsch gelesener Vorname) und übrig gebliebene `@`-Zeichen.

`--bericht-klartext` speichert den Bericht stattdessen als unverschlüsselte `dokument_bericht.txt`.
Nur verwenden, wenn die Datei sicher abgelegt wird.

### Originalwerte wieder einsetzen

```bash
anonym zuruecksetzen datei.docx dokument_zuordnung.enc
# → datei_echt.docx
```

- `datei.docx` darf eine beliebig weiterbearbeitete Fassung sein: umformatiert, gekürzt,
  ergänzt, in Tabellen, Kopf- oder Fußzeilen, Fußnoten, Textfeldern. Die Formatierung bleibt
  erhalten, auch wenn Word einen Platzhalter intern auf mehrere Formatierungsabschnitte verteilt
  hat (z. B. halb fett).
- Ausgabe woandershin: `-o ergebnis.docx`.
- Ganzer Ordner, die passende `*_zuordnung.enc` wird automatisch am Dateinamen erkannt:

  ```bash
  anonym zuruecksetzen ausgang/
  anonym zuruecksetzen bearbeitet/ --zuordnungen ausgang/
  ```

  Zuordnung: `bericht_anonym_v2.docx` → `bericht_zuordnung.enc`. Der Dateiname der .docx muss
  mit dem Namen der ursprünglichen PDF beginnen.
- Platzhalter, die nicht in der Zuordnung stehen, bleiben unverändert und werden gemeldet.

### Begriffslisten

Zwei Textdateien, **ein Begriff pro Zeile**. Zeilen mit `#` sind Kommentare.

- **immer anonymisieren**: z. B. Spitznamen, Firmennamen, Projektnamen.
  Optional mit eigenem Typ: `Projekt Adler | PROJEKT` wird zu `[PROJEKT_1]`, ohne Typ zu `[BEGRIFF_1]`.
- **nie anonymisieren**: Fehlalarme, z. B. `Amtsgericht Köln`, `Bundesagentur für Arbeit`.

```bash
anonym konvertieren dokument.pdf --immer immer.txt --nie nie.txt
```

Ohne Angabe werden automatisch `~/.config/anonym/immer.txt` und `~/.config/anonym/nie.txt`
verwendet, sofern vorhanden.

### Weitere Optionen

| Option | Wirkung |
|---|---|
| `--ohne ORT TELEFON` | diese Typen nicht anonymisieren |
| `--mit-organisationen` | auch Firmen/Behörden anonymisieren (sonst nur im Prüfbericht) |
| `--zeilen auto\|beibehalten\|verbinden` | Zeilenumbrüche im Absatz: `auto` verbindet umbrochenen Fließtext und lässt Adressblöcke unverändert |
| `--keine-drehung`, `--kein-entzerren` | automatische Seitenausrichtung abschalten |
| `--jobs N` | höchstens N Seiten gleichzeitig (bei wenig Arbeitsspeicher oder sehr großen Scans: `--jobs 1`) |
| `--ueberschreiben` | vorhandene Ausgabedateien überschreiben |
| `--passwort-stdin` | Passwort von der Standardeingabe lesen (für Skripte) |

`anonym --help` bzw. `anonym konvertieren --help` zeigt alle Optionen.

---

## Was wird erkannt?

| Platzhalter | Was | Wie |
|---|---|---|
| `PERSON` | Namen | spaCy-NER und Regeln (Anrede „Herrn …“, Titel „Dr. …“, Felder „Name: …“, Unterschrift nach Grußformel) |
| `PERSON_n_VORNAME` / `_NACHNAME` | Teile eines bereits erkannten Namens, z. B. „Herr Beispiel“ | automatisch |
| `ADRESSE` | Straße + Hausnummer (auch „Am Markt 3“, „Hans-Böckler-Str. 2a“) | Regeln |
| `PLZ_ORT` | „12345 Musterstadt“, auch „Frankfurt am Main“ | Regeln |
| `PLZ_ORT_n_ORT`, `ADRESSE_n_STRASSE` | Ort/Straße allein, wenn sie schon als Teil einer Adresse erkannt wurden | automatisch |
| `ORT` | sonstige Ortsnamen | spaCy-NER |
| `GEBURTSDATUM` | Datum nach „geb.“, „geboren am“, „Geburtsdatum:“, „*“ | Regeln |
| `TELEFON` | deutsche Formate inkl. `+49 (0) …`, `(0711) …` | Regeln |
| `EMAIL` | E-Mail-Adressen | Regeln |
| `IBAN` | mit Prüfsumme; deutsche IBAN auch bei OCR-Lesefehlern | Regeln |
| `STEUER_ID` | 11-stellige Steuer-ID mit Prüfziffer (oder nach dem Wort „Steuer-ID“) | Regeln |
| `SV_NUMMER` | Sozial-/Rentenversicherungsnummer | Regeln |
| `AKTENZEICHEN` | „12 O 345/23“, „123 Js 456/24“, „XII ZR 23/20“, „Az.: …“, „Geschäftszeichen: …“ | Regeln |
| `KENNNUMMER` | Kunden-, Vertrags-, Versicherungs-, Steuer-, Mitgliedsnummer u. Ä. (nach dem Kontextwort) | Regeln |
| `BEGRIFF` | Einträge Ihrer Immer-Liste | Liste |

**OCR-Toleranz:** Bei Zahlen gelten typische Lesefehler von Tesseract (`0`↔`O`, `1`↔`l`/`I`) als
Ziffern. Bei Namen wird z. B. „lan“ statt „Ian“ vor einem erkannten Nachnamen mit erfasst.

**Konsistenz:** Jeder gefundene Wert wird zusätzlich überall sonst im Dokument gesucht und
ersetzt. Ein Name, den die Erkennung an einer Stelle übersieht, wird also trotzdem ersetzt,
sobald er an irgendeiner Stelle erkannt wurde.

---

## Sicherheit und Grenzen

- **Keine automatische Erkennung ist perfekt.** Lesen Sie den Prüfbericht, besonders die
  Prüfhinweise, und sehen Sie das anonymisierte Dokument vor der Weitergabe durch. Fehlende
  Begriffe gehören in die Immer-Liste, Fehlalarme in die Nie-Liste.
- **OCR-Fehler**: Wird ein Wert falsch gelesen, steht er auch falsch in der Word-Datei.
  Schlechte Scans (unter 300 dpi, schief, fleckig) erhöhen das Risiko.
- **Dateinamen**: Der Name der Ausgabedatei leitet sich vom PDF-Namen ab. Heißt die PDF
  `Mueller_Max.pdf`, steht der Name auch im Dateinamen der .docx. Benennen Sie solche Dateien
  vorher neutral um.
- **Verschlüsselung**: AES-256-GCM, Schlüssel per scrypt (N=2¹⁷) aus dem Passwort abgeleitet.
  Manipulierte Dateien werden erkannt. **Ohne Passwort lassen sich die Originalwerte nicht
  wiederherstellen**, ein vergessenes Passwort kann niemand zurücksetzen.
- Die verschlüsselten Dateien werden nur für Ihren Benutzer lesbar angelegt (Rechte 0600).
- Metadaten der anonymisierten .docx (Autor, Titel, Datum) sind neutral gesetzt.
- Die Netzwerksperre ist im Test `tests/test_ende_zu_ende.py::test_netzwerk_ist_gesperrt`
  nachgewiesen. Alle Tests laufen mit dieser Sperre.

## Probleme beheben

**`OCR fehlgeschlagen … SubprocessOutputError`**: Tesseract ist abgebrochen. Die Meldung zeigt
darunter den Rückgabewert und die letzten Meldungen von Tesseract.

- *Rückgabewert -9 / „zu wenig Arbeitsspeicher“*: Weniger Seiten parallel verarbeiten:
  `anonym konvertieren dok.pdf --jobs 1`. Andere große Programme schließen.
- Sonst: `--kein-entzerren --keine-drehung` ausprobieren.

**Sehr große Scans** (z. B. 1200 dpi, über 100 Megapixel pro Seite) werden automatisch nur für
die Texterkennung auf etwa 600 dpi verkleinert. Das PDF selbst bleibt unverändert. Für OCR sind
300–400 dpi ideal. Wer selbst scannt, spart mit 300 dpi viel Zeit und Speicher.

## Testdokumente erzeugen

Zum Ausprobieren ohne echte Daten:

```bash
python tests/synthetisch.py beispiele/ 3
anonym konvertieren beispiele/
```

## Projektstruktur

```
anonym/
  cli.py            Kommandozeile (konvertieren, zuruecksetzen, anzeigen)
  pipeline.py       Ablauf je Datei
  ocr.py            OCRmyPDF/Tesseract, Absatz-/Zeilenaufbereitung
  erkennung.py      Presidio + spaCy
  recognizer.py     eigene Regeln für deutsche Formate
  platzhalter.py    konsistente Platzhalter, Immer-/Nie-Liste, Prüfhinweise
  bericht.py        Prüfbericht
  docx_export.py    Word-Export
  zuruecksetzen.py  Rückübersetzung in beliebigen .docx
  tresor.py         Verschlüsselung
  offline.py        Netzwerksperre
tests/              pytest, nur synthetische Daten
```
