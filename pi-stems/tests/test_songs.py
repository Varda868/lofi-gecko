import io
import math
import shutil
import wave

import numpy as np
import pytest

from conftest import SR, wav_lesen, wav_schreiben
from lofi_stems.einstellungen import Einstellungen
from lofi_stems.lager import Unbekannt
from lofi_stems.songs import Abgelehnt, Songs, zeit_text


def einst_fuer(ffmpeg, **mehr):
    return Einstellungen(ffmpeg=ffmpeg, **mehr)


@pytest.fixture
def ablage(tmp_path, ffmpeg):
    return Songs(tmp_path / "daten", einst_fuer(ffmpeg))


def kopie(pfad, tmp_path, name="eingang"):
    ziel = tmp_path / name
    shutil.copy(pfad, ziel)
    return ziel


def test_anlegen_merkt_dauer_und_huelle(ablage, song, tmp_path):
    s = ablage.anlegen("Mein Song.wav", kopie(song, tmp_path))
    assert abs(s["dauer"] - 20) < 0.05
    assert s["name"] == "Mein Song.wav" and s["groesse"] > 0 and s["angelegt"] > 0
    assert len(ablage.huelle(s["id"], 0, s["dauer"], 4000)) == 4000
    ordner = tmp_path / "daten" / "songs" / s["id"]
    assert len((ordner / "huelle.bin").read_bytes()) == math.ceil(s["dauer"] * 100)
    assert ablage.holen(s["id"]) == s and ablage.alle() == [s]


def test_songs_ueberleben_einen_neustart(tmp_path, ffmpeg, song):
    s = Songs(tmp_path / "daten", einst_fuer(ffmpeg)).anlegen("ลาก่อนดอนอีดำ.mp3", kopie(song, tmp_path))
    assert Songs(tmp_path / "daten", einst_fuer(ffmpeg)).holen(s["id"])["name"] == "ลาก่อนดอนอีดำ.mp3"


def test_zu_lang_wird_abgelehnt_und_nichts_bleibt(tmp_path, ffmpeg, song):
    ablage = Songs(tmp_path / "daten", einst_fuer(ffmpeg, max_song_minuten=0.001))
    with pytest.raises(Abgelehnt, match="^Song ist länger als 0.001 Minuten$"):
        ablage.anlegen("lang.wav", kopie(song, tmp_path))
    assert list((tmp_path / "daten" / "songs").iterdir()) == []
    assert ablage.alle() == []


def test_kaputte_datei(ablage, tmp_path):
    kaputt = tmp_path / "eingang"
    kaputt.write_text("das ist kein Ton", encoding="utf-8")
    with pytest.raises(Abgelehnt, match="^kein lesbarer Ton in der Datei$"):
        ablage.anlegen("x.mp3", kaputt)
    assert list((tmp_path / "daten" / "songs").iterdir()) == []


def test_huelle_bereich_und_anzahl(ablage, tmp_path):
    t = np.arange(10 * SR) / SR
    ton = 0.05 * np.sin(2 * np.pi * 330 * t)
    ton[6 * SR:7 * SR] *= 16                       # 6–7 s laut
    wav_schreiben(tmp_path / "laut.wav", np.stack([ton, ton]))
    s = ablage.anlegen("laut.wav", tmp_path / "laut.wav")
    h = ablage.huelle(s["id"], 0, s["dauer"], 50)   # je Wert 0,2 s
    assert isinstance(h, bytes) and len(h) == 50
    assert 30 <= int(np.argmax(np.frombuffer(h, np.uint8))) <= 34
    assert max(h) > 4 * h[0]
    # weniger gespeicherte Werte als verlangt: jeder Wert passend oft wiederholt
    fein = ablage.huelle(s["id"], 6.0, 6.05, 20)
    assert len(fein) == 20 and len(set(fein)) <= 5


def test_ton_ist_kurzes_wav(ablage, song, tmp_path):
    s = ablage.anlegen("song.wav", kopie(song, tmp_path))
    roh = ablage.ton(s["id"], 1, 30)
    assert roh[:4] == b"RIFF"
    with wave.open(io.BytesIO(roh)) as w:
        assert (w.getnchannels(), w.getframerate(), w.getsampwidth()) == (1, 24000, 2)
        assert abs(w.getnframes() - round(min(30, s["dauer"] - 1) * 24000)) <= 1
    with wave.open(io.BytesIO(ablage.ton(s["id"], 5, 2.5))) as w:
        assert abs(w.getnframes() - 60000) <= 1


def test_stueck_hat_genau_die_laenge(ablage, song, tmp_path):
    s = ablage.anlegen("song.wav", kopie(song, tmp_path))
    ziel = tmp_path / "stueck"
    ablage.stueck(s["id"], 0.5, 1.7, ziel)
    d, rate = wav_lesen(ziel)
    assert rate == 44100 and d.shape[0] == 2
    assert abs(d.shape[1] / rate - 1.2) <= 0.01
    assert np.abs(d[0]).max() > 1.5 * np.abs(d[1]).max()   # links bleibt lauter als rechts


def test_zeit_text():
    assert zeit_text(754) == "12:34"
    assert zeit_text(59.9) == "0:59"
    assert zeit_text(3600) == "60:00"
    assert zeit_text(0.5) == "0:00"


@pytest.mark.parametrize("kennung", ["../x", "ABC", "0123456789abcdef", "..", "", "a" * 17])
def test_fremde_kennungen(ablage, kennung):
    for aufruf in (lambda: ablage.holen(kennung), lambda: ablage.loeschen(kennung),
                   lambda: ablage.huelle(kennung, 0, 1, 10), lambda: ablage.ton(kennung, 0, 1)):
        with pytest.raises(Unbekannt):
            aufruf()


def test_unsinnige_zahlen(ablage, song, tmp_path):
    s = ablage.anlegen("song.wav", kopie(song, tmp_path))
    k, d = s["id"], s["dauer"]
    for aufruf in (lambda: ablage.huelle(k, float("nan"), 5, 10), lambda: ablage.huelle(k, -1, 5, 10),
                   lambda: ablage.huelle(k, 0, d + 1, 10), lambda: ablage.huelle(k, 5, 5, 10),
                   lambda: ablage.huelle(k, 0, 5, 0), lambda: ablage.huelle(k, 0, 5, 5000),
                   lambda: ablage.huelle(k, 0, float("inf"), 10), lambda: ablage.huelle(k, "0", 5, 10),
                   lambda: ablage.ton(k, 0, 31), lambda: ablage.ton(k, float("nan"), 5), lambda: ablage.ton(k, d, 5),
                   lambda: ablage.ton(k, 0, 0), lambda: ablage.stueck(k, 3, 2, tmp_path / "z"),
                   lambda: ablage.stueck(k, 0, d + 1, tmp_path / "z"), lambda: ablage.stueck(k, True, 5, tmp_path / "z")):
        with pytest.raises(Abgelehnt):
            aufruf()
    assert not (tmp_path / "z").exists()


def test_stueck_grenzen(tmp_path, ffmpeg, song):
    ablage = Songs(tmp_path / "daten", einst_fuer(ffmpeg, max_minuten=0.25))   # 15 s
    s = ablage.anlegen("song.wav", kopie(song, tmp_path))
    with pytest.raises(Abgelehnt, match="^Stück ist kürzer als 1 Sekunde$"):
        ablage.stueck(s["id"], 2, 2.9, tmp_path / "z")
    with pytest.raises(Abgelehnt, match="^Stück ist länger als 0.25 Minuten$"):
        ablage.stueck(s["id"], 0, 16, tmp_path / "z")


def test_loeschen_und_belegt(ablage, song, tmp_path):
    a = ablage.anlegen("a.wav", kopie(song, tmp_path, "a"))
    b = ablage.anlegen("b.wav", kopie(song, tmp_path, "b"))
    assert ablage.belegt() > 2 * song.stat().st_size
    ablage.loeschen(a["id"])
    assert [x["id"] for x in ablage.alle()] == [b["id"]]
    assert not (tmp_path / "daten" / "songs" / a["id"]).exists()
    with pytest.raises(Unbekannt):
        ablage.holen(a["id"])
