import os
import stat

import pytest

from anonym import tresor


def test_rundlauf(tmp_path):
    p = tmp_path / "z.enc"
    daten = {"art": "zuordnung", "zuordnung": {"[PERSON_1]": "Jürgen Müßig"}}
    tresor.speichern(p, daten, "geheim-123", n_log2=12)
    assert tresor.laden(p, "geheim-123") == daten
    # Klartext darf in der Datei nicht vorkommen
    assert "Müßig".encode() not in p.read_bytes()
    assert b"PERSON_1" not in p.read_bytes()


def test_nur_eigentuemer_darf_lesen(tmp_path):
    p = tmp_path / "z.enc"
    tresor.speichern(p, {"a": 1}, "geheim-123", n_log2=12)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


def test_falsches_passwort(tmp_path):
    p = tmp_path / "z.enc"
    tresor.speichern(p, {"a": 1}, "richtig-123", n_log2=12)
    with pytest.raises(tresor.FalschesPasswort):
        tresor.laden(p, "falsch-123")


@pytest.mark.parametrize("position", [3, 9, 20, 40, -1])
def test_manipulation_wird_erkannt(tmp_path, position):
    p = tmp_path / "z.enc"
    tresor.speichern(p, {"a": 1}, "geheim-123", n_log2=12)
    roh = bytearray(p.read_bytes())
    roh[position] ^= 0x01
    p.write_bytes(bytes(roh))
    with pytest.raises(tresor.TresorFehler):
        tresor.laden(p, "geheim-123")


def test_standardparameter_funktionieren(tmp_path):
    p = tmp_path / "z.enc"
    tresor.speichern(p, {"x": "y"}, "geheim-123")  # scrypt N=2^17
    assert tresor.laden(p, "geheim-123") == {"x": "y"}
