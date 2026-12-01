# CLAUDE.md – Projekt `anonym`

Lokales Kommandozeilen-Tool (Python, Linux/Zorin OS): Bild-PDF → OCR → Anonymisierung → Word,
plus Rückübersetzung mit verschlüsselter Zuordnungstabelle.

## Datenschutz – verbindliche Regeln (haben Vorrang vor allem anderen)

1. **Niemals echte Dokumente öffnen, lesen oder verarbeiten** – auch nicht zum Debuggen,
   auch nicht „nur kurz die erste Seite“, auch nicht, wenn eine Fehlermeldung darauf verweist.
   Das gilt für PDFs, erzeugte .docx-Dateien, Prüfberichte und Zuordnungsdateien (`*.enc`)
   aus echten Läufen. Wenn ein Fehler nur mit echten Daten auftritt: den Nutzer bitten, ihn
   mit einem **synthetischen** Dokument nachzustellen oder die Fehlermeldung ohne Inhalte zu
   beschreiben.
2. **Testdaten sind immer synthetisch**: erfunden mit Faker (Locale `de_DE`) bzw. den
   Generatoren in `tests/synthetisch.py`. Keine echten Namen, Adressen, IBANs usw. in Code,
   Tests, Commits oder Beispielen.
3. **Zur Laufzeit komplett offline**: keine API-Aufrufe, keine Telemetrie, keine Cloud-Dienste,
   keine automatischen Downloads. Modelle (spaCy `de_core_news_lg`, Tesseract `deu`) werden
   ausschließlich einmalig bei der Installation geladen. `anonym/offline.py` sperrt beim
   Programmstart Netzwerkverbindungen; diese Sperre nicht entfernen oder umgehen.
   Keine Abhängigkeit einführen, die zur Laufzeit ins Netz will.
4. Keine Originalwerte in Logs, Fehlermeldungen oder Ausnahmen ausgeben (Ausnahme: der
   verschlüsselte Prüfbericht und der Befehl `anonym anzeigen`, den der Nutzer selbst aufruft).
5. Zuordnungstabelle und Prüfbericht werden nur verschlüsselt geschrieben
   (Klartext-Bericht nur auf ausdrücklichen Wunsch über `--bericht-klartext`).
   Passwörter nie als Kommandozeilenargument, nie loggen, nie speichern.
6. Temporäre Dateien nur in privaten Temp-Verzeichnissen (`tempfile`, Modus 0700) und
   danach löschen.
7. Echte Daten gehören nie ins Git-Repository (`.gitignore` beachten).

## Entwicklung

- venv: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/pip install -e .`
- Tests: `.venv/bin/pytest` (alle Tests laufen mit gesperrtem Netzwerk, siehe `tests/conftest.py`).
- Ziel der Tests: **alle** synthetischen Testdaten werden erkannt und korrekt zurückgesetzt.
- Sprache von Code-Bezeichnern, Ausgaben und Doku: Deutsch.
