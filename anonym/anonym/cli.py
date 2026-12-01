"""Kommandozeile:

    anonym konvertieren   DATEI.pdf|ORDNER ...  -> *_anonym.docx, *_bericht.enc, *_zuordnung.enc
    anonym zuruecksetzen  DATEI.docx|ORDNER [ZUORDNUNG.enc]  -> *_echt.docx
    anonym anzeigen       DATEI.enc   (Prüfbericht oder Zuordnungstabelle anzeigen)
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from .offline import netzwerk_sperren

KONFIG_ORDNER = Path.home() / ".config" / "anonym"
MIN_PASSWORT = 8


def _fehler(msg: str) -> None:
    print(f"Fehler: {msg}", file=sys.stderr)


def _passwort(args, neu: bool) -> str:
    if args.passwort_stdin:
        pw = sys.stdin.readline().rstrip("\n")
    else:
        pw = getpass.getpass("Passwort für die Zuordnungsdatei: ")
        if neu:
            if getpass.getpass("Passwort wiederholen: ") != pw:
                raise SystemExit("Fehler: Passwörter stimmen nicht überein.")
    if neu and len(pw) < MIN_PASSWORT:
        raise SystemExit(f"Fehler: Das Passwort muss mindestens {MIN_PASSWORT} Zeichen haben.")
    if not pw:
        raise SystemExit("Fehler: Kein Passwort angegeben.")
    return pw


def _dateien(pfade: list[str], muster: tuple[str, ...], rekursiv: bool,
             ausschliessen=lambda p: False) -> list[Path]:
    ergebnis: list[Path] = []
    for p in map(Path, pfade):
        if p.is_dir():
            kandidaten = p.rglob("*") if rekursiv else p.iterdir()
            ergebnis.extend(
                sorted(k for k in kandidaten
                       if k.is_file() and k.suffix.lower() in muster
                       and not k.name.startswith(("~$", ".")) and not ausschliessen(k))
            )
        elif p.is_file():
            ergebnis.append(p)
        else:
            _fehler(f"nicht gefunden: {p}")
    return ergebnis


def _liste(explizit: str | None, standardname: str) -> list[str]:
    from .platzhalter import lies_begriffsliste

    if explizit:
        return lies_begriffsliste(explizit)
    standard = KONFIG_ORDNER / standardname
    return lies_begriffsliste(standard) if standard.is_file() else []


# ---------------------------------------------------------------------------

def befehl_konvertieren(args) -> int:
    from .erkennung import TYPEN, Erkenner, ModellFehlt
    from .pipeline import konvertiere
    from .platzhalter import Anonymisierer

    pdfs = _dateien(args.eingabe, (".pdf",), args.rekursiv)
    if not pdfs:
        _fehler("keine PDF-Dateien gefunden.")
        return 1
    ohne = {t.upper() for t in (args.ohne or [])}
    unbekannt = ohne - set(TYPEN)
    if unbekannt:
        _fehler(f"unbekannte Typen bei --ohne: {', '.join(sorted(unbekannt))}. Möglich: {', '.join(TYPEN)}")
        return 2

    passwort = _passwort(args, neu=True)
    print("Lade Sprachmodell …", file=sys.stderr)
    try:
        erkenner = Erkenner()
    except ModellFehlt as e:
        _fehler(str(e))
        return 1
    anonymisierer = Anonymisierer(
        erkenner,
        immer=_liste(args.immer, "immer.txt"),
        nie=_liste(args.nie, "nie.txt"),
        ohne_typen=ohne,
        mit_organisationen=args.mit_organisationen,
    )

    fehler = 0
    for i, pdf in enumerate(pdfs, 1):
        ziel = Path(args.ausgabe) if args.ausgabe else pdf.parent
        print(f"[{i}/{len(pdfs)}] {pdf.name} …", file=sys.stderr)
        try:
            aus, erg = konvertiere(
                pdf, ziel, anonymisierer, passwort,
                bericht_klartext=args.bericht_klartext,
                zeilenmodus=args.zeilen,
                drehen=not args.keine_drehung,
                entzerren=not args.kein_entzerren,
                jobs=args.jobs,
                ueberschreiben=args.ueberschreiben,
            )
        except Exception as e:  # noqa: BLE001 – eine Datei darf den Ordnerlauf nicht abbrechen
            _fehler(f"{pdf.name}: {e}")
            fehler += 1
            continue
        print(
            f"  ✓ {aus.docx.name}, {aus.bericht.name}, {aus.zuordnung.name}  "
            f"({len(erg.treffer)} Treffer, {len(erg.zuordnung)} Platzhalter, "
            f"{len(erg.hinweise)} Prüfhinweise)"
        )
    return 1 if fehler else 0


def befehl_zuruecksetzen(args) -> int:
    from .pipeline import finde_zuordnung, lade_zuordnung, zuruecksetzen
    from .tresor import TresorFehler

    docs = _dateien(
        args.eingabe, (".docx",), args.rekursiv,
        ausschliessen=lambda p: p.stem.endswith("_echt"),
    )
    if not docs:
        _fehler("keine .docx-Dateien gefunden.")
        return 1

    passwort = _passwort(args, neu=False)
    cache: dict[Path, dict[str, str]] = {}
    fehler = 0
    for docx in docs:
        if args.zuordnung:
            zpfad = Path(args.zuordnung)
        else:
            such = [Path(args.zuordnungen)] if args.zuordnungen else [docx.parent]
            zpfad = finde_zuordnung(docx, such)
            if zpfad is None:
                _fehler(f"{docx.name}: keine passende *_zuordnung.enc gefunden "
                        "(Zuordnungsdatei angeben oder --zuordnungen ORDNER).")
                fehler += 1
                continue
        try:
            if zpfad not in cache:
                cache[zpfad] = lade_zuordnung(zpfad, passwort)
        except (TresorFehler, OSError) as e:
            _fehler(str(e))
            fehler += 1
            continue

        if args.ausgabe and len(docs) == 1 and Path(args.ausgabe).suffix.lower() == ".docx":
            ziel = Path(args.ausgabe)
        else:
            ordner = Path(args.ausgabe) if args.ausgabe else docx.parent
            ordner.mkdir(parents=True, exist_ok=True)
            ziel = ordner / f"{docx.stem}_echt.docx"
        try:
            stat = zuruecksetzen(docx, cache[zpfad], ziel, ueberschreiben=args.ueberschreiben)
        except Exception as e:  # noqa: BLE001
            _fehler(f"{docx.name}: {e}")
            fehler += 1
            continue
        print(f"  ✓ {docx.name} → {ziel.name}  ({stat.anzahl} Platzhalter ersetzt, "
              f"Zuordnung: {zpfad.name})")
        fehlend = sorted(set(cache[zpfad]) - set(stat.ersetzt))
        if stat.unbekannt:
            print("    ⚠ Unbekannte Platzhalter (nicht in dieser Zuordnung): "
                  + ", ".join(sorted(stat.unbekannt)))
        if fehlend:
            print(f"    ℹ {len(fehlend)} Platzhalter der Zuordnung kommen im Dokument nicht vor.")
    return 1 if fehler else 0


def befehl_anzeigen(args) -> int:
    from . import tresor

    passwort = _passwort(args, neu=False)
    try:
        daten = tresor.laden(args.datei, passwort)
    except (tresor.TresorFehler, OSError) as e:
        _fehler(str(e))
        return 1
    if daten.get("art") == "bericht":
        print(daten["text"], end="")
    elif daten.get("art") == "zuordnung":
        print(f"Zuordnung für {daten.get('quelle')} (erstellt {daten.get('erstellt')})")
        breite = max((len(k) for k in daten["zuordnung"]), default=10)
        for ph, wert in daten["zuordnung"].items():
            print(f"  {ph:<{breite}}  {wert}")
    else:
        _fehler("unbekannter Dateiinhalt.")
        return 1
    return 0


# ---------------------------------------------------------------------------

def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="anonym",
        description="Bild-PDFs offline per OCR in Text umwandeln, anonymisieren, als Word "
                    "ausgeben – und Originalwerte später wieder einsetzen.",
    )
    sub = p.add_subparsers(dest="befehl", required=True)

    k = sub.add_parser("konvertieren", help="PDF(s) → anonymisierte .docx + Bericht + Zuordnung")
    k.add_argument("eingabe", nargs="+", help="PDF-Dateien und/oder Ordner")
    k.add_argument("-o", "--ausgabe", help="Ausgabeordner (Standard: neben der PDF)")
    k.add_argument("-r", "--rekursiv", action="store_true", help="Unterordner einbeziehen")
    k.add_argument("--immer", help=f"Datei mit Begriffen, die immer anonymisiert werden "
                                   f"(Standard: {KONFIG_ORDNER}/immer.txt, falls vorhanden)")
    k.add_argument("--nie", help=f"Datei mit Begriffen, die nie anonymisiert werden "
                                 f"(Standard: {KONFIG_ORDNER}/nie.txt, falls vorhanden)")
    k.add_argument("--ohne", nargs="+", metavar="TYP", help="Diese Typen nicht anonymisieren, z. B. ORT")
    k.add_argument("--mit-organisationen", action="store_true",
                   help="Auch Organisationen (Firmen, Behörden) anonymisieren")
    k.add_argument("--bericht-klartext", action="store_true",
                   help="Prüfbericht unverschlüsselt als .txt speichern (enthält Originaldaten!)")
    k.add_argument("--zeilen", choices=["auto", "beibehalten", "verbinden"], default="auto",
                   help="Zeilenumbrüche innerhalb von Absätzen (Standard: auto)")
    k.add_argument("--keine-drehung", action="store_true", help="Seiten nicht automatisch drehen")
    k.add_argument("--kein-entzerren", action="store_true", help="Seiten nicht gerade ausrichten")
    k.add_argument("--jobs", type=int, metavar="N",
                   help="Höchstens N Seiten gleichzeitig (Standard: alle CPU-Kerne; "
                        "bei wenig Arbeitsspeicher oder sehr großen Scans 1 oder 2)")
    k.add_argument("--ueberschreiben", action="store_true", help="Vorhandene Ausgaben überschreiben")
    k.add_argument("--passwort-stdin", action="store_true", help="Passwort von stdin lesen (für Skripte)")
    k.set_defaults(func=befehl_konvertieren)

    z = sub.add_parser("zuruecksetzen", help="Originalwerte in .docx wieder einsetzen")
    z.add_argument("eingabe", nargs="+", help=".docx-Datei(en) und/oder Ordner "
                                              "(optional zuletzt: die Zuordnungsdatei .enc)")
    z.add_argument("-o", "--ausgabe", help="Ausgabedatei (.docx, bei einer Datei) oder Ausgabeordner")
    z.add_argument("--zuordnungen", help="Ordner, in dem passende *_zuordnung.enc gesucht werden")
    z.add_argument("-r", "--rekursiv", action="store_true", help="Unterordner einbeziehen")
    z.add_argument("--ueberschreiben", action="store_true", help="Vorhandene Ausgaben überschreiben")
    z.add_argument("--passwort-stdin", action="store_true", help="Passwort von stdin lesen (für Skripte)")
    z.set_defaults(func=befehl_zuruecksetzen)

    a = sub.add_parser("anzeigen", help="Verschlüsselten Prüfbericht/Zuordnung anzeigen")
    a.add_argument("datei", help="*_bericht.enc oder *_zuordnung.enc")
    a.add_argument("--passwort-stdin", action="store_true", help="Passwort von stdin lesen")
    a.set_defaults(func=befehl_anzeigen)
    return p


def main(argv: list[str] | None = None) -> int:
    netzwerk_sperren()  # vor allem anderen: zur Laufzeit kein Netzwerk
    args = parser().parse_args(argv)
    if args.befehl == "zuruecksetzen":
        # „anonym zuruecksetzen datei.docx zuordnung.enc“: .enc aus der Eingabeliste lösen
        enc = [e for e in args.eingabe if e.lower().endswith(".enc")]
        if len(enc) > 1:
            _fehler("bitte höchstens eine Zuordnungsdatei angeben.")
            return 2
        args.zuordnung = enc[0] if enc else None
        args.eingabe = [e for e in args.eingabe if not e.lower().endswith(".enc")]
        if not args.eingabe:
            _fehler("keine .docx-Datei oder kein Ordner angegeben.")
            return 2
    try:
        return args.func(args)
    except KeyboardInterrupt:
        _fehler("abgebrochen.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
