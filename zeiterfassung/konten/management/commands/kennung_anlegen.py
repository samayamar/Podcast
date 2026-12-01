"""Kennung auf der Kommandozeile anlegen – vor allem für die erste Admin-Kennung.

Beispiel:  python manage.py kennung_anlegen --admin --vorgesetzt
"""

from django.core.management.base import BaseCommand, CommandError

from konten.models import Benutzer, erzeuge_erstpasswort
from protokoll.models import Bereich, protokolliere


class Command(BaseCommand):
    help = "Legt eine neue Kennung an und gibt das Erstpasswort einmalig aus."

    def add_arguments(self, parser):
        parser.add_argument("--kennung", help="z. B. MA-01 (Standard: nächste freie)")
        parser.add_argument("--admin", action="store_true")
        parser.add_argument("--vorgesetzt", action="store_true")
        parser.add_argument(
            "--ohne-zeiterfassung",
            action="store_true",
            help="Kennung erfasst keine eigenen Zeiten (z. B. reine Admin-Kennung).",
        )

    def handle(self, *args, **opts):
        kennung = (opts["kennung"] or Benutzer.objects.naechste_kennung()).upper()
        if Benutzer.objects.filter(kennung=kennung).exists():
            raise CommandError(f"Kennung {kennung} existiert bereits.")
        passwort = erzeuge_erstpasswort()
        user = Benutzer.objects.create_user(
            kennung,
            passwort,
            ist_admin=opts["admin"],
            ist_vorgesetzt=opts["vorgesetzt"],
            ist_mitarbeitend=not opts["ohne_zeiterfassung"],
        )
        protokolliere(
            akteur=None,
            betroffen=user,
            bereich=Bereich.SYSTEM,
            aktion="Kennung angelegt (Kommandozeile)",
            objekt=user,
        )
        self.stdout.write(f"Kennung:     {user.kennung}\nRollen:      {user.rollen_text}")
        self.stdout.write(f"Erstpasswort: {passwort}")
        self.stdout.write("Das Passwort muss bei der ersten Anmeldung geändert werden.")
