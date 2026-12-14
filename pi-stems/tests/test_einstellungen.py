import json

import pytest

from lofi_stems.einstellungen import Einstellungen, laden, passwort_eintragen


def test_vorgaben_sind_vorsichtig():
    e = Einstellungen()
    assert e.aufraeumen_tage == 0  # nie ohne Freigabe löschen
    assert e.max_mb == 150 and e.max_minuten == 15 and e.speicher_gb == 10
    assert e.herkunft == ["https://varda868.github.io"]


def test_datei_ueberschreibt_vorgaben(tmp_path):
    f = tmp_path / "e.json"
    f.write_text(json.dumps({"port": 9000, "threads": 2}), encoding="utf-8")
    e = laden(f)
    assert (e.port, e.threads, e.max_mb) == (9000, 2, 150)


def test_tippfehler_in_der_datei_fallen_auf(tmp_path):
    f = tmp_path / "e.json"
    f.write_text('{"trheads": 2}', encoding="utf-8")
    with pytest.raises(ValueError, match="trheads"):
        laden(f)


def test_passwort_eintragen_behaelt_den_rest(tmp_path):
    f = tmp_path / "e.json"
    f.write_text('{"port": 9000}', encoding="utf-8")
    passwort_eintragen(f, "geheim")
    e = laden(f)
    assert e.port == 9000 and e.key_hash.startswith("scrypt$")
    assert "geheim" not in f.read_text(encoding="utf-8")


@pytest.mark.parametrize("adresse", ["0.0.0.0", "::", ""])
def test_dienst_lauscht_nie_auf_allen_adressen(tmp_path, adresse):
    """Der Pi hat keine Firewall und betreibt einen offenen Hotspot."""
    f = tmp_path / "e.json"
    f.write_text(json.dumps({"adresse": adresse}), encoding="utf-8")
    with pytest.raises(ValueError, match="adresse"):
        laden(f)
