from django.conf import settings
from django.db import models


class Bereich(models.TextChoices):
    VERWALTUNG = "verwaltung", "Verwaltung"
    EINSTELLUNGEN = "einstellungen", "Einstellungen"
    ZEIT = "zeit", "Zeiterfassung"
    ABWESENHEIT = "abwesenheit", "Abwesenheit"
    SYSTEM = "system", "System"


class ProtokollUnveraenderbar(Exception):
    pass


class Eintrag(models.Model):
    """Änderungsprotokoll. Einträge werden nur angelegt – nie geändert.

    Zusätzlich verhindert ein Datenbank-Trigger jedes UPDATE (siehe Migration 0002).
    Gelöscht wird nur durch die automatische Löschung nach Ablauf der Aufbewahrungsfrist.
    """

    zeitpunkt = models.DateTimeField(auto_now_add=True, db_index=True)
    akteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    akteur_kennung = models.CharField(max_length=12, blank=True)
    betroffen = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="protokoll_eintraege",
    )
    bereich = models.CharField(max_length=20, choices=Bereich.choices)
    aktion = models.CharField(max_length=100)
    objekt_typ = models.CharField(max_length=50, blank=True)
    objekt_id = models.PositiveBigIntegerField(null=True, blank=True)
    vorher = models.JSONField(null=True, blank=True)
    nachher = models.JSONField(null=True, blank=True)
    begruendung = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-zeitpunkt", "-id"]
        verbose_name = "Protokolleintrag"
        verbose_name_plural = "Protokolleinträge"

    def __str__(self):
        return f"{self.zeitpunkt:%d.%m.%Y %H:%M} {self.akteur_kennung} {self.aktion}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ProtokollUnveraenderbar("Protokolleinträge dürfen nicht geändert werden.")
        super().save(*args, **kwargs)


def protokolliere(
    *,
    akteur,
    bereich,
    aktion,
    betroffen=None,
    objekt=None,
    vorher=None,
    nachher=None,
    begruendung="",
):
    return Eintrag.objects.create(
        akteur=akteur if getattr(akteur, "pk", None) else None,
        akteur_kennung=getattr(akteur, "kennung", "") or "System",
        betroffen=betroffen,
        bereich=bereich,
        aktion=aktion,
        objekt_typ=type(objekt).__name__ if objekt is not None else "",
        objekt_id=getattr(objekt, "pk", None),
        vorher=vorher,
        nachher=nachher,
        begruendung=begruendung or "",
    )
