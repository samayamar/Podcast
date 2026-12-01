"""Verwaltung durch Admins: Kennungen, Passwörter, 2FA, Einstellungen, Protokoll."""

from django.contrib import messages
from django.db import transaction
from django.forms.models import model_to_dict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django_otp.plugins.otp_totp.models import TOTPDevice

from kern.models import Einstellungen
from kern.rechte import nur_admin
from protokoll.models import Bereich, Eintrag, protokolliere

from .forms import BenutzerForm, EinstellungenForm
from .models import Benutzer, erzeuge_erstpasswort


def _als_dict(obj, felder):
    daten = model_to_dict(obj, fields=felder)
    return {
        k: (str(v) if v is not None and not isinstance(v, bool | int) else v)
        for k, v in daten.items()
    }


def _aktive_admins_ausser(user):
    return Benutzer.objects.filter(ist_admin=True, is_active=True).exclude(pk=user.pk).count()


@nur_admin
def kennungen(request):
    return render(
        request,
        "verwaltung/kennungen.html",
        {"kennungen": Benutzer.objects.select_related("vorgesetzt")},
    )


@nur_admin
def kennung_anlegen(request):
    form = BenutzerForm(
        request.POST or None, initial={"kennung": Benutzer.objects.naechste_kennung()}
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            neu = form.save(commit=False)
            passwort = erzeuge_erstpasswort()
            neu.set_password(passwort)
            neu.muss_passwort_aendern = True
            neu.save()
            protokolliere(
                akteur=request.user,
                betroffen=neu,
                bereich=Bereich.VERWALTUNG,
                aktion="Kennung angelegt",
                objekt=neu,
                nachher=_als_dict(neu, BenutzerForm.Meta.fields),
            )
        return render(
            request,
            "verwaltung/erstpasswort.html",
            {"kennung": neu, "passwort": passwort, "neu": True},
        )
    return render(request, "verwaltung/kennung_form.html", {"form": form, "neu": True})


@nur_admin
def kennung_bearbeiten(request, pk):
    obj = get_object_or_404(Benutzer, pk=pk)
    vorher = _als_dict(obj, BenutzerForm.Meta.fields)
    form = BenutzerForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        if (
            obj.pk == request.user.pk
            and not form.cleaned_data["ist_admin"]
            and _aktive_admins_ausser(request.user) == 0
        ):
            form.add_error("ist_admin", "Es muss mindestens eine aktive Admin-Kennung geben.")
        else:
            obj = form.save()
            nachher = _als_dict(obj, BenutzerForm.Meta.fields)
            if nachher != vorher:
                protokolliere(
                    akteur=request.user,
                    betroffen=obj,
                    bereich=Bereich.VERWALTUNG,
                    aktion="Kennung geändert",
                    objekt=obj,
                    vorher=vorher,
                    nachher=nachher,
                )
            messages.success(request, f"{obj.kennung} gespeichert.")
            return redirect("verwaltung:kennungen")
    return render(
        request,
        "verwaltung/kennung_form.html",
        {"form": form, "neu": False, "kennung": obj},
    )


@nur_admin
@require_POST
def passwort_zuruecksetzen(request, pk):
    obj = get_object_or_404(Benutzer, pk=pk)
    passwort = erzeuge_erstpasswort()
    obj.set_password(passwort)  # macht bestehende Sitzungen der Kennung ungültig
    obj.muss_passwort_aendern = True
    obj.save(update_fields=["password", "muss_passwort_aendern"])
    protokolliere(
        akteur=request.user,
        betroffen=obj,
        bereich=Bereich.VERWALTUNG,
        aktion="Passwort zurückgesetzt",
        objekt=obj,
    )
    return render(request, "verwaltung/erstpasswort.html", {"kennung": obj, "passwort": passwort})


@nur_admin
@require_POST
def zwei_faktor_zuruecksetzen(request, pk):
    obj = get_object_or_404(Benutzer, pk=pk)
    anzahl, _ = TOTPDevice.objects.filter(user=obj).delete()
    if anzahl:
        protokolliere(
            akteur=request.user,
            betroffen=obj,
            bereich=Bereich.VERWALTUNG,
            aktion="Zwei-Faktor-Anmeldung zurückgesetzt",
            objekt=obj,
        )
    messages.success(
        request,
        f"Zwei-Faktor-Anmeldung für {obj.kennung} zurückgesetzt. "
        "Sie wird bei der nächsten Anmeldung neu eingerichtet.",
    )
    return redirect("verwaltung:kennungen")


@nur_admin
@require_POST
def aktiv_umschalten(request, pk):
    obj = get_object_or_404(Benutzer, pk=pk)
    if obj.is_active and obj.ist_admin and _aktive_admins_ausser(obj) == 0:
        messages.error(request, "Die letzte aktive Admin-Kennung kann nicht deaktiviert werden.")
        return redirect("verwaltung:kennungen")
    obj.is_active = not obj.is_active
    obj.deaktiviert_am = None if obj.is_active else timezone.now()
    obj.save(update_fields=["is_active", "deaktiviert_am"])
    protokolliere(
        akteur=request.user,
        betroffen=obj,
        bereich=Bereich.VERWALTUNG,
        aktion="Kennung aktiviert" if obj.is_active else "Kennung deaktiviert",
        objekt=obj,
    )
    messages.success(request, f"{obj.kennung} {'aktiviert' if obj.is_active else 'deaktiviert'}.")
    return redirect("verwaltung:kennungen")


@nur_admin
def einstellungen(request):
    obj = Einstellungen.laden()
    vorher = _als_dict(obj, EinstellungenForm.Meta.fields)
    form = EinstellungenForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        nachher = _als_dict(obj, EinstellungenForm.Meta.fields)
        if nachher != vorher:
            protokolliere(
                akteur=request.user,
                bereich=Bereich.EINSTELLUNGEN,
                aktion="Einstellungen geändert",
                objekt=obj,
                vorher=vorher,
                nachher=nachher,
            )
        messages.success(request, "Einstellungen gespeichert.")
        return redirect("verwaltung:einstellungen")
    return render(request, "verwaltung/einstellungen.html", {"form": form})


@nur_admin
def protokoll(request):
    eintraege = Eintrag.objects.filter(
        bereich__in=[Bereich.VERWALTUNG, Bereich.EINSTELLUNGEN, Bereich.SYSTEM]
    )[:200]
    return render(request, "verwaltung/protokoll.html", {"eintraege": eintraege})
