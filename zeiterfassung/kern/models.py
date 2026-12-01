from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

BUNDESLAENDER = [
    ("BW", "Baden-Württemberg"),
    ("BY", "Bayern"),
    ("BE", "Berlin"),
    ("BB", "Brandenburg"),
    ("HB", "Bremen"),
    ("HH", "Hamburg"),
    ("HE", "Hessen"),
    ("MV", "Mecklenburg-Vorpommern"),
    ("NI", "Niedersachsen"),
    ("NW", "Nordrhein-Westfalen"),
    ("RP", "Rheinland-Pfalz"),
    ("SL", "Saarland"),
    ("SN", "Sachsen"),
    ("ST", "Sachsen-Anhalt"),
    ("SH", "Schleswig-Holstein"),
    ("TH", "Thüringen"),
]


class Sondertag(models.TextChoices):
    ARBEITSTAG = "arbeitstag", "normaler Arbeitstag"
    HALB = "halb", "halber Arbeitstag"
    FREI = "frei", "arbeitsfrei"


class Einstellungen(models.Model):
    """Globale Einstellungen – es gibt genau einen Datensatz (pk=1)."""

    bundesland = models.CharField(
        "Bundesland (Feiertage)", max_length=2, choices=BUNDESLAENDER, default="BY"
    )
    aufbewahrung_monate = models.PositiveSmallIntegerField(
        "Aufbewahrungsfrist (Monate)",
        default=24,
        validators=[MinValueValidator(24), MaxValueValidator(120)],
        help_text="Daten werden nach Ablauf dieser Frist (ab Monatsende) automatisch gelöscht. "
        "Mindestens 24 Monate (§ 16 Abs. 2 ArbZG).",
    )
    urlaub_standard_tage = models.DecimalField(
        "Standard-Urlaubsanspruch (Tage/Jahr bei 5-Tage-Woche)",
        max_digits=4,
        decimal_places=1,
        default=30,
        validators=[MinValueValidator(20)],
    )
    urlaub_verfall_monat = models.PositiveSmallIntegerField(
        "Resturlaub verfällt im Folgejahr am – Monat",
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    urlaub_verfall_tag = models.PositiveSmallIntegerField(
        "– Tag", default=31, validators=[MinValueValidator(1), MaxValueValidator(31)]
    )
    urlaub_uebertrag_max = models.DecimalField(
        "Höchstens übertragbare Tage",
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        help_text="Leer lassen = unbegrenzt.",
    )
    halbe_urlaubstage = models.BooleanField("Halbe Urlaubstage erlaubt", default=True)
    heiligabend = models.CharField(
        "24. Dezember", max_length=10, choices=Sondertag.choices, default=Sondertag.HALB
    )
    silvester = models.CharField(
        "31. Dezember", max_length=10, choices=Sondertag.choices, default=Sondertag.HALB
    )

    class Meta:
        verbose_name = "Einstellungen"
        verbose_name_plural = "Einstellungen"

    def __str__(self):
        return "Einstellungen"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def laden(cls) -> "Einstellungen":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
