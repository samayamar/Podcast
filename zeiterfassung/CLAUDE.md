# CLAUDE.md – Zeiterfassung mit Employee Self-Service

Diese Regeln gelten für jede Änderung an diesem Projekt. Sie sind verbindlich.

## Grundprinzip: Pseudonymisierung
- **Keine Klarnamen** in der App, im Code, in Tests, Fixtures, Logs oder Beispielen.
  Mitarbeitende existieren nur als Kennung (`MA-01`, `MA-02`, …). Die Zuordnung zu
  echten Personen liegt offline beim Arbeitgeber.
- **Keine weiteren identifizierenden Daten** speichern: keine E-Mail-Adressen,
  Telefonnummern, Geburtsdaten, Adressen, Fotos, Standortdaten, Geräte-IDs.
  Das Benutzermodell hat bewusst keine Felder dafür – keine hinzufügen.
- **Krankheit:** nur Zeitraum und Ja/Nein „AU liegt vor“. Niemals Diagnosen,
  Dokumente oder Uploads.
- **Freitextfelder** nur, wo unbedingt nötig, kurz begrenzt (max. 200 Zeichen) und
  immer mit dem Hinweis: „Bitte keine Namen oder Gesundheitsdaten eintragen.“
  (Template-Schnipsel `includes/freitext_hinweis.html`).
- **Benachrichtigungen** nur innerhalb der App. Kein E-Mail-Versand, keine Push-Dienste.

## Rollen und Zugriff
- Rollen sind kombinierbar: `ist_mitarbeitend`, `ist_vorgesetzt`, `ist_admin`.
- Mitarbeitende sehen und bearbeiten **nur eigene** Daten.
- Vorgesetzte genehmigen Anträge und sehen Auswertungen **ihres Teams**
  (Kennungen mit `vorgesetzt=<diese Kennung>`). Niemand genehmigt eigene Anträge.
- Admins verwalten Kennungen, Passwörter, 2FA und Einstellungen – sie sehen
  **keine** Zeit- oder Abwesenheitsdaten, sofern sie nicht zusätzlich Vorgesetzte sind.
- Im Teamkalender sehen andere Mitarbeitende nur „abwesend“, den Grund nur Vorgesetzte.
- Jede View prüft Rechte serverseitig. Querysets immer auf den Benutzer bzw. sein
  Team einschränken – nie IDs aus der URL ungeprüft übernehmen.

## Nachvollziehbarkeit
- Erfasste Zeiten werden nach dem Tag nicht direkt geändert, sondern nur über
  Korrekturanträge mit Begründung, die Vorgesetzte genehmigen.
- Das Änderungsprotokoll (`protokoll.Eintrag`) wird nur ergänzt, nie geändert.
  Original und Änderung bleiben sichtbar (bis zur Löschfrist).

## Datenschutz und Sicherheit
- **Keine externen Ressourcen:** keine CDNs, keine Google Fonts, kein Tracking,
  keine Analytics. Alle Skripte liegen unter `static/vendor/` (Version im Dateinamen),
  Schriften sind System-Schriften. Die Content-Security-Policy erlaubt nur `'self'`.
  Keine Inline-Skripte und keine Inline-Styles in Templates.
- Passwörter mit Argon2. Erstpasswort muss beim ersten Login geändert werden.
  Passwort-Reset nur durch Admins. TOTP-Pflicht für Vorgesetzte und Admins.
- Brute-Force-Schutz (django-axes, IP nur gekürzt), Sitzungs-Timeout.
- Logs ohne vollständige IP-Adressen, Aufbewahrung höchstens 7 Tage.
- Aufbewahrungsfrist einstellbar (Standard 24 Monate), danach automatische Löschung.

## Technik
- Django + PostgreSQL, serverseitig gerendert, HTMX für kleine Interaktionen.
- Oberfläche komplett auf Deutsch, mobil zuerst (funktioniert am Handy und am PC).
- Zeitzone `Europe/Berlin`; intern werden Zeitpunkte als UTC (aware datetimes) gespeichert.
- Fachlogik (Zeitberechnung, Urlaubskonto, Löschung) in reinen Funktionen/Services,
  nicht in Views – damit sie gut testbar ist.
- Code-Bezeichner gern deutsch für Fachbegriffe (`Buchung`, `Abwesenheit`).

## Tests
- `pytest` (siehe README). Pflicht-Tests für: Zeitberechnung, Urlaubskonto,
  Zugriffsrechte, automatische Löschung.
- **Nur erfundene Testdaten** (Kennungen wie `MA-90`, keine echten Namen/Daten).
- Neue Views brauchen einen Zugriffsrechte-Test (fremde Daten → 403/404).
- Vor jedem Commit: `ruff check .` und `pytest`.
