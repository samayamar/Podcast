"""IP-Adressen werden nie vollständig verarbeitet oder gespeichert."""

import ipaddress


def kuerze_ip(ip: str | None) -> str:
    """IPv4 auf /24, IPv6 auf /48 kürzen (z. B. 203.0.113.42 -> 203.0.113.0)."""
    if not ip:
        return ""
    try:
        adresse = ipaddress.ip_address(ip.strip())
    except ValueError:
        return ""
    praefix = 24 if adresse.version == 4 else 48
    return str(ipaddress.ip_network(f"{adresse}/{praefix}", strict=False).network_address)


def gekuerzte_ip(request) -> str:
    """Für django-axes: Sperre arbeitet nur mit der gekürzten Adresse.

    Hinter Caddy steht die echte Adresse in X-Forwarded-For (erster Eintrag).
    """
    weitergeleitet = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = weitergeleitet.split(",")[0] if weitergeleitet else request.META.get("REMOTE_ADDR")
    return kuerze_ip(ip)
