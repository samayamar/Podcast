import re
import secrets

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

KENNUNG_MUSTER = r"^[A-Z]{2,5}-\d{2,4}$"
kennung_validator = RegexValidator(
    KENNUNG_MUSTER, "Kennung im Format MA-01 (Großbuchstaben, Bindestrich, Ziffern)."
)

# Ohne leicht verwechselbare Zeichen (0/O, 1/l/I)
_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def erzeuge_erstpasswort() -> str:
    """Zufälliges Einmal-Passwort, z. B. 'h7Kp-x3Qm-T9wa'."""
    teile = ["".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(3)]
    return "-".join(teile)


class BenutzerManager(BaseUserManager):
    def get_by_natural_key(self, kennung):
        return self.get(kennung__iexact=(kennung or "").strip())

    def naechste_kennung(self, praefix: str = "MA") -> str:
        nummern = [
            int(m.group(1))
            for k in self.filter(kennung__startswith=f"{praefix}-").values_list(
                "kennung", flat=True
            )
            if (m := re.match(rf"^{praefix}-(\d+)$", k))
        ]
        return f"{praefix}-{(max(nummern, default=0) + 1):02d}"

    def create_user(self, kennung, password=None, **extra):
        user = self.model(kennung=kennung.upper().strip(), **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user


class Benutzer(AbstractBaseUser):
    """Ein pseudonymes Konto. Bewusst OHNE Name, E-Mail, Telefon, Geburtsdatum, Adresse."""

    kennung = models.CharField(
        "Kennung", max_length=12, unique=True, validators=[kennung_validator]
    )
    ist_mitarbeitend = models.BooleanField("Mitarbeitende/r (erfasst Zeiten)", default=True)
    ist_vorgesetzt = models.BooleanField("Vorgesetzte/r", default=False)
    ist_admin = models.BooleanField("Admin", default=False)
    vorgesetzt = models.ForeignKey(
        "self",
        verbose_name="Genehmigt durch (Vorgesetzte/r)",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="team",
        limit_choices_to={"ist_vorgesetzt": True, "is_active": True},
    )
    eintritt = models.DateField(
        "Eintritt", null=True, blank=True, help_text="Für anteiligen Urlaubsanspruch."
    )
    austritt = models.DateField("Austritt", null=True, blank=True)
    is_active = models.BooleanField("Aktiv", default=True)
    muss_passwort_aendern = models.BooleanField(default=True)
    angelegt_am = models.DateTimeField(auto_now_add=True)
    deaktiviert_am = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "kennung"
    REQUIRED_FIELDS: list[str] = []

    objects = BenutzerManager()

    class Meta:
        verbose_name = "Kennung"
        verbose_name_plural = "Kennungen"
        ordering = ["kennung"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(vorgesetzt=models.F("id")),
                name="nicht_eigene_vorgesetzte",
            )
        ]

    def __str__(self):
        return self.kennung

    def clean(self):
        super().clean()
        self.kennung = (self.kennung or "").upper().strip()

    @property
    def braucht_2fa(self) -> bool:
        return self.ist_vorgesetzt or self.ist_admin

    @property
    def rollen_text(self) -> str:
        rollen = []
        if self.ist_mitarbeitend:
            rollen.append("Mitarbeitende/r")
        if self.ist_vorgesetzt:
            rollen.append("Vorgesetzte/r")
        if self.ist_admin:
            rollen.append("Admin")
        return ", ".join(rollen) or "–"

    def hat_2fa_geraet(self) -> bool:
        from django_otp.plugins.otp_totp.models import TOTPDevice

        return TOTPDevice.objects.filter(user=self, confirmed=True).exists()

    def ist_vorgesetzt_von(self, anderer: "Benutzer") -> bool:
        return self.ist_vorgesetzt and anderer.vorgesetzt_id == self.pk and anderer.pk != self.pk
