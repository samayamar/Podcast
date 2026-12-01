"""Zugriffsrechte. Jede View prüft serverseitig – nie nur über ausgeblendete Links."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def rolle_erforderlich(*rollen):
    """Erlaubt Zugriff, wenn der Benutzer mindestens eine der Rollen hat.

    Rollen: "mitarbeitend", "vorgesetzt", "admin".
    """

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not any(getattr(user, f"ist_{r}", False) for r in rollen):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


nur_admin = rolle_erforderlich("admin")
nur_vorgesetzte = rolle_erforderlich("vorgesetzt")
nur_mitarbeitende = rolle_erforderlich("mitarbeitend")
