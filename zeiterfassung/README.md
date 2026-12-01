# Zeiterfassung mit Employee Self-Service

Web-App zur Zeiterfassung für ein kleines Team (ca. 10 Personen). Die Oberfläche ist
auf Deutsch und funktioniert am Handy und am PC.

**Grundprinzip Pseudonymisierung:** Die App kennt keine Namen, nur Kennungen wie
`MA-01`. Die Zuordnung Kennung ↔ Person führt der Arbeitgeber offline. Die verbindlichen
Projektregeln stehen in [CLAUDE.md](CLAUDE.md).

## Stand

| Meilenstein | Inhalt | Status |
|---|---|---|
| M0 | Grundgerüst, CI | ✅ |
| M1 | Konten, Rollen, Login, 2FA, Brute-Force-Schutz, Verwaltung, Protokoll | ✅ |
| M2 | Zeiterfassung, Soll-Zeit, Feiertage, Überstunden, ArbZG-Hinweise | offen |
| M3 | Korrekturanträge, Monatsabschluss | offen |
| M4 | Urlaub, Krankheit, Abwesenheiten, Teamkalender | offen |
| M5 | Auswertungen, PDF/CSV-Export, DSGVO-Auskunft | offen |
| M6 | Automatische Löschung, Log-Datenschutz | offen |
| M7 | Produktionsbetrieb, Backup, Betriebsanleitung | offen |
| M8 | Deployment auf den Server | offen |

## Lokale Entwicklung

Voraussetzungen: Python 3.12+, PostgreSQL 16 (oder Docker).

```bash
cd zeiterfassung
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DJANGO_DEBUG=1           # erlaubt unsicheren Entwicklungs-Schlüssel
# PostgreSQL: Datenbank "zeit", Benutzer "zeit", Passwort "zeit" auf localhost
python manage.py migrate
python manage.py kennung_anlegen --admin --vorgesetzt   # gibt Erstpasswort aus
python manage.py runserver
```

Alternativ mit Docker: `docker compose -f compose.dev.yaml up` → http://localhost:8000

### Tests

```bash
DJANGO_DEBUG=1 pytest
ruff check .
```

Tests verwenden ausschließlich erfundene Kennungen (`MA-90` … `MA-99`).

## Erste Anmeldung

1. Kennung mit Erstpasswort anmelden → eigenes Passwort festlegen (mind. 10 Zeichen).
2. Vorgesetzte und Admins richten danach die Zwei-Faktor-Anmeldung mit einer
   Authenticator-App ein (z. B. FreeOTP, Aegis, Google/Microsoft Authenticator).

Passwort vergessen oder Handy verloren? Ein Admin setzt unter *Verwaltung → Kennungen*
das Passwort bzw. die Zwei-Faktor-Anmeldung zurück.
