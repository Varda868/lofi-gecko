import numpy as np
import pytest
from conftest import ANTEILE, SR, wav_lesen, wav_schreiben

from lofi_stems import SPUREN
from lofi_stems.einstellungen import Einstellungen
from lofi_stems.trennen import Fehler, verarbeiten


@pytest.fixture
def einst(tmp_path, modell, ffmpeg):
    return Einstellungen(daten=str(tmp_path), modell=str(modell), ffmpeg=ffmpeg, threads=2, max_temp=0)


@pytest.fixture
def ordner(tmp_path):
    o = tmp_path / "auftrag"
    o.mkdir()
    return o


def test_sechs_spuren_in_beiden_formaten(einst, ordner, song):
    (ordner / "eingang").write_bytes(song.read_bytes())
    verarbeiten(ordner, einst)
    for s in SPUREN:
        voll, rate = wav_lesen(ordner / f"{s}.full.wav")
        assert (voll.shape, rate) == ((2, 20 * SR), 44100)
        app, rate = wav_lesen(ordner / f"{s}.app.wav")
        assert app.shape[0] == 1 and rate == 24000
        assert abs(app.shape[1] - 20 * 24000) <= 1


def test_spuren_landen_unter_dem_richtigen_namen(einst, ordner, song):
    (ordner / "eingang").write_bytes(song.read_bytes())
    verarbeiten(ordner, einst)
    orig, _ = wav_lesen(song)
    mitte = slice(SR, 19 * SR)
    for s, anteil in ANTEILE.items():
        voll, _ = wav_lesen(ordner / f"{s}.full.wav")
        assert np.abs(voll[:, mitte] - anteil * orig[:, mitte]).max() < 2e-3, s


def test_summe_ergibt_das_original_ohne_naht(einst, ordner, song):
    """Die Überlappungen liegen bei 5,85 s, 11,7 s und 17,55 s."""
    (ordner / "eingang").write_bytes(song.read_bytes())
    verarbeiten(ordner, einst)
    orig, _ = wav_lesen(song)
    summe = sum(wav_lesen(ordner / f"{s}.full.wav")[0] for s in SPUREN)
    assert np.abs(summe[:, 10:] - orig[:, 10:]).max() < 5e-3


def test_app_fassung_ist_links_rechts_gemittelt(einst, ordner, song):
    (ordner / "eingang").write_bytes(song.read_bytes())
    verarbeiten(ordner, einst)
    orig, _ = wav_lesen(song)
    app, _ = wav_lesen(ordner / "drums.app.wav")
    soll = 0.4 * np.sqrt(np.mean(orig.mean(0)[SR:19 * SR] ** 2))
    ist = np.sqrt(np.mean(app[0, 24000:19 * 24000] ** 2))
    assert ist == pytest.approx(soll, rel=0.01)


def test_fast_leere_spuren_sind_markiert(einst, ordner, song):
    (ordner / "eingang").write_bytes(song.read_bytes())
    spuren = verarbeiten(ordner, einst)["spuren"]
    assert {s["name"]: s["empty"] for s in spuren} == {
        "drums": False, "bass": False, "other": False, "vocals": False, "guitar": True, "piano": True}


def test_zu_laute_spuren_werden_gemeinsam_leiser(einst, ordner, tmp_path, ffmpeg):
    """Ein Modell darf über Vollaussteuerung liefern; das Verhältnis der Spuren bleibt gleich."""
    import onnx
    from onnx import numpy_helper
    m = onnx.load(einst.modell)
    g = next(i for i in m.graph.initializer if i.name == "g")
    g.CopyFrom(numpy_helper.from_array(np.array([1.5, 0.5, 0, 0, 0, 0], np.float32).reshape(1, 6, 1, 1), "g"))
    laut = tmp_path / "laut.onnx"
    onnx.save(m, laut)
    t = np.arange(5 * SR) / SR
    wav_schreiben(ordner / "eingang", np.tile(0.9 * np.sin(2 * np.pi * 200 * t), (2, 1)))
    einst.modell = str(laut)
    erg = verarbeiten(ordner, einst)
    d, b = (wav_lesen(ordner / f"{s}.full.wav")[0][:, 100:] for s in ("drums", "bass"))
    assert 0.97 < np.abs(d).max() <= 1.0
    assert np.abs(d).max() / np.abs(b).max() == pytest.approx(3, rel=0.01)
    assert erg["gain"] == pytest.approx(1 / 1.35, rel=0.02)


def test_mono_und_andere_abtastrate_gehen(einst, ordner):
    t = np.arange(3 * 22050) / 22050
    wav_schreiben(ordner / "eingang", 0.5 * np.sin(2 * np.pi * 300 * t)[None], 22050)
    erg = verarbeiten(ordner, einst)
    assert erg["dauer"] == pytest.approx(3, abs=0.05)


def test_fortschritt_steigt_bis_100_mit_restzeit(einst, ordner, song):
    (ordner / "eingang").write_bytes(song.read_bytes())
    meldungen = []
    verarbeiten(ordner, einst, lambda **f: meldungen.append(f))
    werte = [m["fortschritt"] for m in meldungen if "fortschritt" in m]
    assert werte == sorted(werte) and len(werte) >= 4 and werte[-1] <= 100
    assert all(m["restzeit"] >= 0 for m in meldungen if m.get("restzeit") is not None)


def test_zu_langer_song_wird_abgelehnt(einst, ordner, song):
    (ordner / "eingang").write_bytes(song.read_bytes())
    einst.max_minuten = 0.2
    with pytest.raises(Fehler, match="länger als"):
        verarbeiten(ordner, einst)


@pytest.mark.parametrize("inhalt", [b"kein Ton", b"", b"#EXTM3U\n#EXTINF:5,\nsong.wav\n", b"ffconcat version 1.0\nfile song.wav\n"])
def test_was_kein_ton_ist_wird_abgelehnt(einst, ordner, song, inhalt):
    """Auch Wiedergabelisten: ffmpeg soll darüber keine anderen Dateien des Pi öffnen."""
    (ordner / "song.wav").write_bytes(song.read_bytes())
    (ordner / "eingang").write_bytes(inhalt)
    with pytest.raises(Fehler, match="kein lesbarer Ton"):
        verarbeiten(ordner, einst)


def test_zwischendateien_sind_danach_weg(einst, ordner, song):
    (ordner / "eingang").write_bytes(song.read_bytes())
    verarbeiten(ordner, einst)
    soll = {"eingang"} | {f"{s}.{f}.wav" for s in SPUREN for f in ("full", "app")}
    assert {f.name for f in ordner.iterdir()} == soll
