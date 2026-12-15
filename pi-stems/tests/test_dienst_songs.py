import io
import wave
from urllib.parse import quote

import numpy as np
from conftest import SR, wav_lesen, wav_schreiben
from starlette.testclient import TestClient
from test_dienst import anpassen, c, datei, warten  # noqa: F401

from lofi_stems.dienst import app_bauen


def hochladen(c, pfad, name="Mein Song.wav"):
    return c.post("/songs", content=pfad.read_bytes(), headers={"X-Lofi-Name": quote(name)})


def neuer_song(c, pfad, name="Mein Song.wav"):
    r = hochladen(c, pfad, name)
    assert r.status_code == 201, r.text
    return r.json()


def reste(tmp_path):
    return [p.name for p in (tmp_path / "daten/annahme").iterdir()] + [p.name for p in (tmp_path / "daten/songs").iterdir()]


def test_song_hin_und_zurueck(c, song):  # noqa: F811
    s = neuer_song(c, song, "ลาก่อน.mp3")
    assert abs(s["dauer"] - 20) < 0.05 and s["name"] == "ลาก่อน.mp3"
    assert c.get("/songs").json() == {"songs": [s]}
    h = c.get(f"/songs/{s['id']}/huelle", params={"von": 0, "bis": s["dauer"], "n": 300})
    assert h.status_code == 200 and h.headers["content-type"] == "application/octet-stream" and len(h.content) == 300
    t = c.get(f"/songs/{s['id']}/ton", params={"von": 2, "dauer": 5})
    assert t.status_code == 200 and t.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(t.content)) as w:
        assert (w.getnchannels(), w.getframerate(), w.getnframes()) == (1, 24000, 120000)
    assert c.delete(f"/songs/{s['id']}").status_code == 200
    assert c.get("/songs").json() == {"songs": []}
    assert c.get(f"/songs/{s['id']}/huelle", params={"von": 0, "bis": 1, "n": 10}).status_code == 404


def test_stueck_wird_getrennt_und_heisst_richtig(c, song):  # noqa: F811
    s = neuer_song(c, song, "ทดสอบ.wav")
    r = c.post(f"/songs/{s['id']}/teile", json={"von": 0.5, "bis": 1.7})
    assert r.status_code == 201, r.text
    assert r.json()["name"] == "ทดสอบ 0:00–0:01.wav"
    j = warten(c, r.json()["id"], "fertig", "fehler")
    assert j["status"] == "fertig", j
    voll = c.get(f"/jobs/{j['id']}/stems/vocals", params={"fmt": "full"})
    assert voll.headers["content-disposition"].endswith("_vocals.wav\"") or "_vocals.wav" in voll.headers["content-disposition"]
    with wave.open(io.BytesIO(voll.content)) as w:
        assert abs(w.getnframes() / w.getframerate() - 1.2) <= 0.01
    namen = {e["meta"]["file"] for e in c.get("/bib").json()["eintraege"]}
    assert "ทดสอบ 0:00–0:01_vocals" in namen and "ทดสอบ 0:00–0:01_drums" in namen
    # zweites Stück aus demselben Song, ohne neues Hochladen
    r2 = c.post(f"/songs/{s['id']}/teile", json={"von": 61 / 4, "bis": 19})
    assert r2.status_code == 201 and r2.json()["name"] == "ทดสอบ 0:15–0:19.wav"


def test_punkte_im_songnamen_bleiben_im_spurnamen(c, song):  # noqa: F811
    s = neuer_song(c, song, "Mr. Bean Folge 3.mp3")
    a = c.post(f"/songs/{s['id']}/teile", json={"von": 1, "bis": 3}).json()
    assert a["name"] == "Mr. Bean Folge 3 0:01–0:03.wav"
    assert warten(c, a["id"], "fertig", "fehler")["status"] == "fertig"
    assert "Mr. Bean Folge 3 0:01–0:03_vocals" in {e["meta"]["file"] for e in c.get("/bib").json()["eintraege"]}


def test_lange_songnamen_behalten_bereich_und_endung(c, song):  # noqa: F811
    """Befund I1: der Name wurde erst zusammengesetzt und dann auf 120 Zeichen gekürzt."""
    lang = ("ลาก่อนดอนอีดำ - ศิลปิน ft. TEST Gast [dQw4w9WgXcQ] " * 3)[:116] + ".mp3"
    s = neuer_song(c, song, lang)
    namen = [c.post(f"/songs/{s['id']}/teile", json=t).json()["name"] for t in ({"von": 1, "bis": 3}, {"von": 5, "bis": 7})]
    assert all(len(n) <= 120 for n in namen), namen
    assert namen[0].endswith(" 0:01–0:03.wav") and namen[1].endswith(" 0:05–0:07.wav"), namen
    assert namen[0].startswith("ลาก่อนดอนอีดำ - ศิลปิน ft. TEST Gast")
    assert warten(c, c.get("/jobs").json()["jobs"][0]["id"], "fertig", "fehler")["status"] == "fertig"
    spuren = {e["meta"]["file"] for e in c.get("/bib").json()["eintraege"]}
    assert any(n.endswith(" 0:01–0:03_vocals") or n.endswith(" 0:05–0:07_vocals") for n in spuren), spuren


def test_stueck_grenzen(datei, song, tmp_path):  # noqa: F811
    anpassen(datei, max_minuten=0.25)   # 15 s
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:  # noqa: F811
        s = neuer_song(c, song)
        weg = f"/songs/{s['id']}/teile"
        for rumpf, text in (({"von": 5, "bis": 5}, "Stück liegt nicht im Song"), ({"von": 6, "bis": 5}, "Stück liegt nicht im Song"),
                            ({"von": 2, "bis": 2.9}, "Stück ist kürzer als 1 Sekunde"),
                            ({"von": 0, "bis": 16}, "Stück ist länger als 0.25 Minuten"),
                            ({"von": 0, "bis": 25}, "Stück liegt nicht im Song"),
                            ({"von": "a", "bis": 5}, "Zeitangabe ist keine Zahl"), ({"von": True, "bis": 5}, "Zeitangabe ist keine Zahl"),
                            ({"von": 1}, "von und bis fehlen"), ([1, 2], "von und bis fehlen")):
            r = c.post(weg, json=rumpf)
            assert (r.status_code, r.json()["fehler"]) == (400, text), rumpf
        assert c.post(weg, content=b"NaN-Kram{", headers={"Content-Type": "application/json"}).status_code == 400
        assert c.post(weg, content=b'{"von": NaN, "bis": 5}').json()["fehler"] == "Zeitangabe ist keine Zahl"
        assert c.post("/songs/0123456789abcdef/teile", json={"von": 1, "bis": 3}).status_code == 404
        assert c.post("/songs/..%2F..%2Fx/teile", json={"von": 1, "bis": 3}).status_code == 404
        assert c.get("/jobs").json()["jobs"] == []
    assert list((tmp_path / "daten/annahme").iterdir()) == []


def test_huelle_und_ton_pruefen_zahlen(c, song):  # noqa: F811
    s = neuer_song(c, song)
    weg = f"/songs/{s['id']}"
    for params in ({"von": "x", "bis": 1, "n": 10}, {"von": 0, "bis": 1, "n": "zehn"}, {"von": 0, "bis": 1},
                   {"von": 0, "bis": "inf", "n": 10}, {"von": 0, "bis": 1, "n": 0}, {"von": 0, "bis": 1, "n": 4001},
                   {"von": 0, "bis": 99, "n": 10}, {"von": "nan", "bis": 1, "n": 10}):
        assert c.get(weg + "/huelle", params=params).status_code == 400, params
    for params in ({"von": 0, "dauer": 31}, {"von": "x", "dauer": 5}, {"von": 0}, {"von": 99, "dauer": 5}, {"von": -1, "dauer": 5}):
        assert c.get(weg + "/ton", params=params).status_code == 400, params


def test_song_loeschen_waehrend_stueck_laeuft(c, song):  # noqa: F811
    s = neuer_song(c, song)
    a = c.post(f"/songs/{s['id']}/teile", json={"von": 0, "bis": 20}).json()
    assert c.delete(f"/songs/{s['id']}").status_code == 200
    assert warten(c, a["id"], "fertig", "fehler")["status"] == "fertig"


def test_grenzen_beim_hochladen_lassen_nichts_liegen(datei, song, tmp_path):  # noqa: F811
    anpassen(datei, max_mb=0.5)
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:  # noqa: F811
        r = hochladen(c, song)
        assert r.status_code == 413 and "MB" in r.json()["fehler"]
        assert reste(tmp_path) == []
    anpassen(datei, max_mb=150, max_song_minuten=0.1)
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:  # noqa: F811
        r = hochladen(c, song)
        assert (r.status_code, r.json()["fehler"]) == (400, "Song ist länger als 0.1 Minuten")
        r = c.post("/songs", content=b"kein Ton", headers={"X-Lofi-Name": "x.mp3"})
        assert (r.status_code, r.json()["fehler"]) == (400, "kein lesbarer Ton in der Datei")
        assert reste(tmp_path) == []
    anpassen(datei, max_song_minuten=180, songs_gb=1e-6)   # 1 kB
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:  # noqa: F811
        neuer_song(c, song)
        r = hochladen(c, song)
        assert r.status_code == 507 and "Songs" in r.json()["fehler"]
        assert len(c.get("/songs").json()["songs"]) == 1


def test_ping_meldet_songs(c, song):  # noqa: F811
    p = c.get("/ping").json()
    assert p["version"] == "1.2.0"
    assert p["songs"] == {"anzahl": 0, "belegt_gb": 0, "grenze_gb": 5, "max_song_minuten": 180}
    neuer_song(c, song)
    p = c.get("/ping").json()["songs"]
    assert p["anzahl"] == 1 and p["belegt_gb"] == round(song.stat().st_size / 1e9, 2)


def test_lauter_abschnitt_in_der_huelle(c, tmp_path):  # noqa: F811
    t = np.arange(10 * SR) / SR
    ton = 0.05 * np.sin(2 * np.pi * 330 * t)
    ton[2 * SR:3 * SR] *= 16
    wav_schreiben(tmp_path / "laut.wav", np.stack([ton, ton]))
    s = neuer_song(c, tmp_path / "laut.wav")
    h = np.frombuffer(c.get(f"/songs/{s['id']}/huelle", params={"von": 0, "bis": 10, "n": 10}).content, np.uint8)
    assert int(np.argmax(h)) == 2
    d, _ = wav_lesen(tmp_path / "laut.wav")
    assert d.shape[1] == 10 * SR
