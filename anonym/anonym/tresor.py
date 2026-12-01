"""Passwortgeschützte, verschlüsselte Dateien (Zuordnungstabelle, Prüfbericht).

Format:  MAGIC (8 Byte) | log2(N) für scrypt (1 Byte) | Salt (16) | Nonce (12) | Ciphertext+Tag
Schlüssel: scrypt(Passwort, Salt, N=2^17, r=8, p=1) -> 256 Bit;  Verschlüsselung: AES-256-GCM.
Header (MAGIC, N, Salt) ist als „associated data“ authentifiziert – jede Manipulation fällt auf.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"ANONYM\x00\x01"
STANDARD_N_LOG2 = 17  # 2^17 -> ca. 128 MiB Speicher, ca. 0,3–1 s pro Ableitung


class TresorFehler(Exception):
    pass


class FalschesPasswort(TresorFehler):
    pass


def _schluessel(passwort: str, salt: bytes, n_log2: int) -> bytes:
    kdf = Scrypt(salt=salt, length=32, n=2**n_log2, r=8, p=1)
    return kdf.derive(passwort.encode("utf-8"))


def speichern(pfad: str | Path, daten: dict, passwort: str, n_log2: int = STANDARD_N_LOG2) -> None:
    if not passwort:
        raise TresorFehler("Leeres Passwort ist nicht erlaubt.")
    salt = os.urandom(16)
    nonce = os.urandom(12)
    kopf = MAGIC + bytes([n_log2]) + salt
    klartext = json.dumps(daten, ensure_ascii=False).encode("utf-8")
    geheim = AESGCM(_schluessel(passwort, salt, n_log2)).encrypt(nonce, klartext, kopf)
    pfad = Path(pfad)
    # Datei nur für den Eigentümer lesbar anlegen (0600)
    fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(kopf + nonce + geheim)


def laden(pfad: str | Path, passwort: str) -> dict:
    roh = Path(pfad).read_bytes()
    if not roh.startswith(MAGIC) or len(roh) < len(MAGIC) + 1 + 16 + 12 + 16:
        raise TresorFehler(f"{Path(pfad).name}: keine gültige anonym-Datei.")
    n_log2 = roh[len(MAGIC)]
    if not 10 <= n_log2 <= 22:
        raise TresorFehler(f"{Path(pfad).name}: ungültige Parameter.")
    p = len(MAGIC) + 1
    salt, nonce, geheim = roh[p:p + 16], roh[p + 16:p + 28], roh[p + 28:]
    kopf = roh[:p + 16]
    try:
        klartext = AESGCM(_schluessel(passwort, salt, n_log2)).decrypt(nonce, geheim, kopf)
    except InvalidTag:
        raise FalschesPasswort(
            f"{Path(pfad).name}: falsches Passwort oder Datei beschädigt/verändert."
        ) from None
    return json.loads(klartext.decode("utf-8"))
