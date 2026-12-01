import base64

import qrcode
import qrcode.image.svg
from django.contrib import messages
from django.contrib.auth import logout, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice

from protokoll.models import Bereich, protokolliere

from .forms import AnmeldeForm, NeuesPasswortForm, TokenForm


class AnmeldenView(auth_views.LoginView):
    template_name = "konten/anmelden.html"
    authentication_form = AnmeldeForm
    redirect_authenticated_user = True


@require_POST
def abmelden(request):
    logout(request)
    messages.info(request, "Sie wurden abgemeldet.")
    return redirect("konten:anmelden")


@login_required
def passwort_aendern(request):
    user = request.user
    form = NeuesPasswortForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        user.muss_passwort_aendern = False
        user.save(update_fields=["muss_passwort_aendern"])
        update_session_auth_hash(request, user)
        protokolliere(
            akteur=user,
            betroffen=user,
            bereich=Bereich.VERWALTUNG,
            aktion="Passwort selbst geändert",
            objekt=user,
        )
        messages.success(request, "Ihr Passwort wurde geändert.")
        return redirect("kern:start")
    return render(
        request,
        "konten/passwort_aendern.html",
        {"form": form, "erstpasswort": user.muss_passwort_aendern},
    )


def _qr_svg(daten: str) -> str:
    bild = qrcode.make(daten, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    return bild.to_string(encoding="unicode")


@login_required
def zwei_faktor_einrichten(request):
    user = request.user
    if user.hat_2fa_geraet():
        return redirect("kern:start")
    geraet = TOTPDevice.objects.filter(user=user, confirmed=False).first()
    if geraet is None:
        geraet = TOTPDevice.objects.create(user=user, name="Authenticator", confirmed=False)
    form = TokenForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if geraet.verify_token(form.cleaned_data["token"]):
            geraet.confirmed = True
            geraet.save()
            otp_login(request, geraet)
            protokolliere(
                akteur=user,
                betroffen=user,
                bereich=Bereich.VERWALTUNG,
                aktion="Zwei-Faktor-Anmeldung eingerichtet",
                objekt=user,
            )
            messages.success(request, "Die Zwei-Faktor-Anmeldung ist eingerichtet.")
            return redirect("kern:start")
        form.add_error("token", "Der Code stimmt nicht. Bitte erneut versuchen.")
    geheimnis = base64.b32encode(geraet.bin_key).decode()
    return render(
        request,
        "konten/zwei_faktor_einrichten.html",
        {
            "form": form,
            "qr_svg": mark_safe(_qr_svg(geraet.config_url)),  # noqa: S308 – selbst erzeugtes SVG
            "geheimnis": " ".join(geheimnis[i : i + 4] for i in range(0, len(geheimnis), 4)),
        },
    )


@login_required
def zwei_faktor_pruefen(request):
    user = request.user
    if user.is_verified():
        return redirect("kern:start")
    geraet = TOTPDevice.objects.filter(user=user, confirmed=True).first()
    if geraet is None:
        return redirect("kern:start")
    form = TokenForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        erlaubt, _ = geraet.verify_is_allowed()
        if erlaubt and geraet.verify_token(form.cleaned_data["token"]):
            otp_login(request, geraet)
            return redirect(request.GET.get("next") or "kern:start")
        if not erlaubt:
            form.add_error(None, "Zu viele Fehlversuche. Bitte kurz warten und erneut versuchen.")
        else:
            form.add_error("token", "Der Code stimmt nicht.")
    return render(request, "konten/zwei_faktor_pruefen.html", {"form": form})
