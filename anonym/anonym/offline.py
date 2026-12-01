"""Netzwerksperre: Das Tool arbeitet zur Laufzeit ausschließlich offline.

Wird beim Programmstart aktiviert. Jeder Versuch, eine Internet-Verbindung (IPv4/IPv6)
aufzubauen oder einen Hostnamen aufzulösen, löst eine Ausnahme aus. Lokale Unix-Sockets
(z. B. für Prozess-Kommunikation) bleiben erlaubt.
"""

from __future__ import annotations

import os
import socket


class NetzwerkGesperrt(RuntimeError):
    pass


_aktiv = False


def _verboten(*_args, **_kwargs):
    raise NetzwerkGesperrt("anonym arbeitet offline – Netzwerkzugriff ist gesperrt.")


def netzwerk_sperren() -> None:
    global _aktiv
    if _aktiv:
        return
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def connect(self, adresse):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            _verboten()
        return original_connect(self, adresse)

    def connect_ex(self, adresse):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            _verboten()
        return original_connect_ex(self, adresse)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.create_connection = _verboten
    socket.getaddrinfo = _verboten
    socket.gethostbyname = _verboten
    socket.gethostbyname_ex = _verboten

    # Vorsorglich: bekannte Bibliotheken in den Offline-Modus versetzen
    for var in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
        os.environ.setdefault(var, "1")
    _aktiv = True
