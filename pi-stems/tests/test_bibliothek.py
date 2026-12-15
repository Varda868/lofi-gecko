import json
import time

import numpy as np
import pytest
from conftest import wav_schreiben

from lofi_stems.bibliothek import Bibliothek, Voll, app_kennung
from lofi_stems.lager import Unbekannt

F, G = "f-abc12-20250", "f-zz9-100"
KENNUNGEN = [  # mit der App berechnet: Name, Abtastwerte bei 24 kHz, Kennung
    ("ลาก่อนดอนอีดำ_vocals", 4860000, "f-mq9vfa-20250"),
    ("Song 🎵_drums", 600006, "f-1x0yodb-2500"),
    ("a_bass", 24120, "f-1bfeg3h-100"),
    ("x_other", 2520, "f-wa88sp-11"),
]


@pytest.fixture
def bib(tmp_path):
    return Bibliothek(tmp_path / "daten")


def ablegen(bib, tmp_path, inhalt=b"\x01\x02" * 100, art="files", kennung=F):
    f = tmp_path / "hoch"
    f.write_bytes(inhalt)
    return bib.ton_ablegen(art, kennung, f)


def test_eintrag_ueberlebt_neustart(tmp_path, bib):
    bib.sichern("files", F, 1000, {"name": "ลาก่อน", "dur": 202.5})
    ablegen(bib, tmp_path)
    e = Bibliothek(tmp_path / "daten").holen("files", F)
    assert (e["meta"]["name"], e["geaendert"], e["ton"], e["geloescht"]) == ("ลาก่อน", 1000, 200, False)
    assert Bibliothek(tmp_path / "daten").ton("files", F).read_bytes() == b"\x01\x02" * 100


def test_der_neuere_stand_gewinnt(bib):
    bib.sichern("sets", "set-1", 2000, {"name": "neu"})
    assert bib.sichern("sets", "set-1", 1000, {"name": "alt"})["meta"]["name"] == "neu"
    assert bib.sichern("sets", "set-1", 3000, {"name": "neuer"})["meta"]["name"] == "neuer"


def test_nur_aenderungen_seit_dem_letzten_abgleich(bib):
    bib.sichern("files", F, 1, {})
    rev, alle = bib.seit(0)
    assert [e["id"] for e in alle] == [F]
    assert bib.seit(rev) == (rev, [])
    bib.sichern("files", G, 1, {})
    neu, aenderungen = bib.seit(rev)
    assert neu > rev and [e["id"] for e in aenderungen] == [G]


def test_aelterer_stand_zaehlt_nicht_als_aenderung(bib):
    bib.sichern("files", F, 5, {})
    rev, _ = bib.seit(0)
    bib.sichern("files", F, 4, {"name": "alt"})
    bib.sichern("files", F, 5, {"name": "gleich alt"})
    assert bib.seit(rev) == (rev, [])


def test_zaehler_laeuft_nach_neustart_weiter(tmp_path, bib):
    bib.sichern("files", F, 1, {})
    bib.loeschen("files", F)
    rev, _ = bib.seit(0)
    neu = Bibliothek(tmp_path / "daten")
    assert neu.seit(0)[0] == rev
    neu.sichern("files", G, 1, {})
    assert neu.seit(0)[0] > rev


def test_geloeschtes_hinterlaesst_einen_merkzettel_aber_keinen_ton(tmp_path, bib):
    bib.sichern("files", F, 1000, {"name": "x"})
    ablegen(bib, tmp_path)
    pfad = bib.ton("files", F)
    bib.loeschen("files", F)
    assert not pfad.exists() and bib.belegt() < 1000
    e = Bibliothek(tmp_path / "daten").seit(0)[1][0]
    assert (e["geloescht"], e["ton"], e["meta"]) == (True, None, {})
    with pytest.raises(Unbekannt):
        bib.ton("files", F)
    with pytest.raises(Unbekannt):
        ablegen(bib, tmp_path)


def test_geloeschtes_kommt_nur_mit_neuerem_stand_zurueck(bib):
    bib.sichern("files", F, 1000, {"name": "x"})
    weg = bib.loeschen("files", F)
    assert bib.sichern("files", F, 1000, {"name": "x"})["geloescht"] is True   # altes Gerät meldet sich wieder
    assert bib.sichern("files", F, weg["geaendert"] + 1, {"name": "x"})["geloescht"] is False


def test_loeschen_gilt_auch_wenn_eine_uhr_vorgeht(bib):
    morgen = int(time.time() * 1000) + 86_400_000
    bib.sichern("files", F, morgen, {})
    bib.loeschen("files", F)
    assert bib.sichern("files", F, morgen, {})["geloescht"] is True


@pytest.mark.parametrize("art,kennung", [
    ("files", "../x"), ("files", "a/b"), ("files", "a.json"), ("files", ""), ("files", "x" * 81), ("files", "a\n"),
    ("../auftraege", F), ("ton", F), ("", F)])
def test_fremde_arten_und_kennungen(bib, art, kennung):
    for tat in (lambda: bib.sichern(art, kennung, 1, {}), lambda: bib.holen(art, kennung),
                lambda: bib.loeschen(art, kennung), lambda: bib.ton(art, kennung)):
        with pytest.raises(Unbekannt):
            tat()


@pytest.mark.parametrize("geaendert,meta", [("1", {}), (0, {}), (-1, {}), (True, {}), (1.5, {}), (2 ** 60, {}), (1, []), (1, None),
                                            (1, {"x": "y" * 2_100_000})])
def test_unsinnige_angaben_werden_abgelehnt(bib, geaendert, meta):
    with pytest.raises(ValueError):
        bib.sichern("files", F, geaendert, meta)
    assert bib.seit(0)[1] == []


def test_unlesbare_datei_stoert_die_anderen_nicht(tmp_path, bib):
    bib.sichern("files", F, 1, {})
    kaputt = tmp_path / "daten/bibliothek/files" / f"{G}.json"
    kaputt.write_text("{", encoding="utf-8")
    assert [e["id"] for e in Bibliothek(tmp_path / "daten").seit(0)[1]] == [F]
    assert kaputt.exists()


# ---------- Übernahme fertiger Trennungen ----------

@pytest.mark.parametrize("name,anzahl,kennung", KENNUNGEN)
def test_kennung_wie_in_der_app(name, anzahl, kennung):
    """Muss zu libSaveBuffer in index.html passen, sonst gäbe es jede Spur doppelt."""
    assert app_kennung(name, anzahl) == kennung


def test_getrennte_spur_wird_uebernommen(tmp_path, bib):
    wav = tmp_path / "vocals.app.wav"
    wav_schreiben(wav, 0.5 * np.sin(np.arange(24000 * 2) / 10)[None], 24000)
    e = bib.spur_uebernehmen("ลาก่อน", "vocals", wav)
    assert e["id"] == app_kennung("ลาก่อน_vocals", 48000)
    assert e["meta"]["file"] == e["meta"]["name"] == "ลาก่อน_vocals"
    assert (e["meta"]["dur"], e["meta"]["size"], e["ton"], e["meta"]["bpm"]) == (2.0, 96000, 96000, 0)
    ton = np.frombuffer(bib.ton("files", e["id"]).read_bytes(), "<i2")
    assert len(ton) == 48000 and abs(ton).max() == pytest.approx(16384, abs=60)
    assert wav.exists()


def test_uebernahme_laesst_eigene_namen_in_ruhe(tmp_path, bib):
    wav = tmp_path / "x.wav"
    wav_schreiben(wav, np.zeros((1, 2400)), 24000)
    e = bib.spur_uebernehmen("Lied", "bass", wav)
    bib.sichern("files", e["id"], e["geaendert"] + 5, {**e["meta"], "label": "Mein Bass"})
    assert bib.spur_uebernehmen("Lied", "bass", wav)["meta"]["label"] == "Mein Bass"
    bib.loeschen("files", e["id"])
    assert bib.spur_uebernehmen("Lied", "bass", wav)["geloescht"] is False   # bewusst neu getrennt


def test_json_auf_der_platte_ist_lesbar(tmp_path, bib):
    bib.sichern("sets", "set-17", 1, {"name": "ลาก่อน"})
    assert "ลาก่อน" in (tmp_path / "daten/bibliothek/sets/set-17.json").read_text(encoding="utf-8")
    assert json.loads((tmp_path / "daten/bibliothek/sets/set-17.json").read_text(encoding="utf-8"))["rev"] == 1


def test_obergrenze_gilt_fuer_den_ton(tmp_path):
    bib = Bibliothek(tmp_path / "daten", max_bytes=300)
    bib.sichern("files", F, 1, {})
    bib.sichern("files", G, 1, {})
    ablegen(bib, tmp_path)
    with pytest.raises(Voll):
        ablegen(bib, tmp_path, kennung=G)
    assert bib.holen("files", G)["ton"] is None and bib.belegt() == 200
    ablegen(bib, tmp_path, inhalt=b"x" * 250)   # ersetzt den eigenen Ton, passt also
    assert bib.belegt() == 250


def test_volle_bibliothek_bekommt_keine_halbe_spur(tmp_path):
    bib = Bibliothek(tmp_path / "daten", max_bytes=1000)
    wav = tmp_path / "x.wav"
    wav_schreiben(wav, np.zeros((1, 2400)), 24000)
    with pytest.raises(Voll):
        bib.spur_uebernehmen("Lied", "bass", wav)
    assert bib.seit(0) == (0, []) and not list((tmp_path / "daten/bibliothek/files").iterdir())
