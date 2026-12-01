def navigation(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    return {
        "rolle_mitarbeitend": user.ist_mitarbeitend,
        "rolle_vorgesetzt": user.ist_vorgesetzt,
        "rolle_admin": user.ist_admin,
    }
