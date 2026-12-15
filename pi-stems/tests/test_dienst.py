import json
import time
from urllib.parse import quote

import numpy as np
import pytest
from conftest import wav_lesen, wav_schreiben
from starlette.testclient import TestClient

from lofi_stems.dienst import app_bauen
from lofi_stems.passwort import hash_bilden

APP = "https://varda868.github.io"
HASH = hash_bilden("geheim")


@pytest.fixture
def datei(tmp_path, modell, ffmpeg):
    f = tmp_path / "einstellungen.json"
    f.write_text(json.dumps({"daten": str(tmp_path / "daten"), "modell": str(modell), "ffmpeg": ffmpeg,
                             "key_hash": HASH, "max_temp": 0, "reserve_gb": 0}), encoding="utf-8")
    return f


def anpassen(datei, **felder):
    datei.write_text(json.dumps({**json.loads(datei.read_text(encoding="utf-8")), **felder}), encoding="utf-8")


@pytest.fixture
def lang(tmp_path):
    """10 Minuten, damit ein Auftrag lange genug läuft, um ihn zu stören."""
    f = tmp_path / "lang.wav"
    wav_schreiben(f, 0.3 * np.sin(np.arange(600 * 8000) / 5)[None], 8000)
    return f


@pytest.fixture
def c(datei):
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as client:
        yield client


def senden(c, pfad, name="Mein Song.wav"):
    r = c.post("/jobs", content=pfad.read_bytes(), headers={"X-Lofi-Name": quote(name)})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def warten(c, kennung, *status, frist=60):
    ende = time.time() + frist
    while time.time() < ende:
        j = c.get(f"/jobs/{kennung}").json()
        if j["status"] in status:
            return j
        time.sleep(0.05)
    raise AssertionError(f"nach {frist} s noch: {j}")


# ---------- Zugriffsschutz ----------

@pytest.mark.parametrize("methode,pfad", [
    ("GET", "/ping"), ("GET", "/jobs"), ("POST", "/jobs"), ("GET", "/jobs/0123456789abcdef"),
    ("GET", "/jobs/0123456789abcdef/stems/drums"), ("DELETE", "/jobs/0123456789abcdef"), ("GET", "/gibtsnicht"),
    ("GET", "/songs"), ("POST", "/songs"), ("DELETE", "/songs/0123456789abcdef"),
    ("GET", "/songs/0123456789abcdef/huelle?von=0&bis=1&n=10"), ("GET", "/songs/0123456789abcdef/ton?von=0&dauer=1"),
    ("POST", "/songs/0123456789abcdef/teile")])
def test_ohne_schluessel_geht_nichts(c, methode, pfad):
    assert c.request(methode, pfad, headers={"X-Lofi-Key": ""}).status_code == 401
    assert c.request(methode, pfad, headers={"X-Lofi-Key": "falsch"}).status_code == 401


def test_durchprobieren_wird_gebremst(datei):
    with TestClient(app_bauen(datei)) as c:
        antworten = [c.get("/ping", headers={"X-Lofi-Key": f"f{i}"}).status_code for i in range(11)]
    assert antworten[0] == 401 and antworten[-1] == 429


def test_preflight_der_app_wird_ohne_schluessel_beantwortet(datei):
    with TestClient(app_bauen(datei)) as c:
        r = c.options("/jobs", headers={"Origin": APP, "Access-Control-Request-Method": "POST",
                                        "Access-Control-Request-Headers": "x-lofi-key,x-lofi-name,content-type",
                                        "Access-Control-Request-Private-Network": "true"})
    assert r.status_code == 204
    assert r.headers["access-control-allow-origin"] == APP
    assert {"x-lofi-key", "x-lofi-name", "content-type"} <= set(
        r.headers["access-control-allow-headers"].lower().replace(" ", "").split(","))
    assert {"GET", "POST", "DELETE"} <= set(r.headers["access-control-allow-methods"].replace(" ", "").split(","))
    assert r.headers["access-control-allow-private-network"] == "true"


def test_fremde_seiten_kommen_auch_mit_schluessel_nicht_durch(c):
    for fremd in ("https://example.org", "https://varda868.github.io.example.org", "null", "http://varda868.github.io"):
        r = c.get("/ping", headers={"Origin": fremd})
        assert r.status_code == 403 and "access-control-allow-origin" not in r.headers


def test_app_kann_auch_fehler_lesen(c):
    r = c.get("/ping", headers={"Origin": APP, "X-Lofi-Key": "falsch"})
    assert r.status_code == 401 and r.headers["access-control-allow-origin"] == APP
    assert "Passwort" in r.json()["fehler"]


@pytest.mark.parametrize("passwort", ["Glück & ลาก่อน", "100%", "a+b c"])
def test_passwort_mit_sonderzeichen(datei, passwort):
    """Kopfzeilen können nur einfache Zeichen, die App schickt es daher mit encodeURIComponent."""
    anpassen(datei, key_hash=hash_bilden(passwort))
    with TestClient(app_bauen(datei)) as c:
        assert c.get("/ping", headers={"X-Lofi-Key": quote(passwort, safe="")}).status_code == 200


# ---------- Aufträge ----------

def test_ping_zeigt_den_zustand(c):
    p = c.get("/ping", headers={"Origin": APP}).json()
    assert p["version"] and p["modell"] == "mini.onnx"
    assert p["warteschlange"] == 0 and p["frei_gb"] > 0 and "temperatur" in p and p["belegt_gb"] == 0


def test_vom_hochladen_bis_zur_fertigen_spur(c, song, tmp_path):
    kennung = senden(c, song, "ลาก่อนดอนอีดำ.mp3")
    j = warten(c, kennung, "fertig", "fehler")
    assert j["status"] == "fertig", j
    assert j["name"] == "ลาก่อนดอนอีดำ.mp3" and j["fortschritt"] == 100 and j["dauer"] == 20
    assert {s["name"]: s["empty"] for s in j["spuren"]}["piano"] is True
    for fmt, kanaele, rate in (("app", 1, 24000), ("full", 2, 44100)):
        r = c.get(f"/jobs/{kennung}/stems/drums?fmt={fmt}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("audio/")
        (tmp_path / "x.wav").write_bytes(r.content)
        d, ist = wav_lesen(tmp_path / "x.wav")
        assert (d.shape[0], ist) == (kanaele, rate)


def test_liste_zeigt_alle_auftraege(c, song):
    ids = [senden(c, song, f"{i}.wav") for i in range(2)]
    assert [j["id"] for j in c.get("/jobs").json()["jobs"]] == ids


def test_unbekannte_auftraege_und_spuren(c, song):
    kennung = senden(c, song)
    warten(c, kennung, "fertig")
    assert c.get("/jobs/0123456789abcdef").status_code == 404
    for spur in ("eingang", "auftrag.json", "..%2F..%2Feinstellungen.json", "Drums", "drums.full.wav"):
        assert c.get(f"/jobs/{kennung}/stems/{spur}").status_code == 404, spur
    assert c.get(f"/jobs/..%2F..%2Fdaten/stems/drums").status_code == 404
    assert c.get(f"/jobs/{kennung}/stems/drums?fmt=../x").status_code == 400


def test_spur_vor_dem_ende_gibt_es_noch_nicht(c, lang):
    kennung = senden(c, lang)
    assert c.get(f"/jobs/{kennung}/stems/drums").status_code == 409


def test_immer_nur_einer_auf_einmal(c, lang, song):
    a, b = senden(c, lang, "a"), senden(c, song, "b")
    warten(c, a, "läuft")
    while True:
        stati = [j["status"] for j in c.get("/jobs").json()["jobs"]]
        assert stati.count("läuft") <= 1
        if stati[0] == "fertig":
            break
        assert stati[1] == "wartet"
        time.sleep(0.1)
    assert warten(c, b, "fertig", "fehler")["status"] == "fertig"


def test_laufender_auftrag_zeigt_fortschritt_und_restzeit(c, lang):
    kennung = senden(c, lang)
    warten(c, kennung, "läuft")
    for _ in range(400):
        j = c.get(f"/jobs/{kennung}").json()
        if 0 < j["fortschritt"] < 97 and j["restzeit"] is not None:
            return
        time.sleep(0.02)
    raise AssertionError(j)


def test_loeschen_stoppt_den_laufenden_und_der_naechste_kommt_dran(c, lang, song):
    a, b = senden(c, lang), senden(c, song)
    warten(c, a, "läuft")
    assert c.delete(f"/jobs/{a}").status_code == 200
    assert c.get(f"/jobs/{a}").status_code == 404
    assert warten(c, b, "fertig", "fehler")["status"] == "fertig"


def test_kaputte_datei_wird_fehler_und_haelt_niemanden_auf(c, song, tmp_path):
    kaputt = tmp_path / "x.mp3"
    kaputt.write_bytes(b"das ist kein Ton")
    a, b = senden(c, kaputt), senden(c, song)
    j = warten(c, a, "fertig", "fehler")
    assert j["status"] == "fehler" and "kein lesbarer Ton" in j["fehler"]
    assert warten(c, b, "fertig", "fehler")["status"] == "fertig"


# ---------- Grenzen ----------

def test_leerer_upload_wird_abgelehnt(c):
    assert c.post("/jobs", content=b"").status_code == 400
    assert c.get("/jobs").json()["jobs"] == []


def test_zu_grosser_upload_hinterlaesst_nichts(datei, tmp_path):
    anpassen(datei, max_mb=0.01)

    def stueckweise():
        for _ in range(20):
            yield b"x" * 1000
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:
        assert c.post("/jobs", content=b"x" * 20000).status_code == 413
        assert c.post("/jobs", content=stueckweise()).status_code == 413
        assert c.get("/jobs").json()["jobs"] == []
    assert [f for f in (tmp_path / "daten").rglob("*") if f.is_file() and f.name != "kennung"] == []


def test_volles_lager_nimmt_nichts_mehr_an(datei, song):
    anpassen(datei, speicher_gb=0.001)
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:
        erster = senden(c, song)
        warten(c, erster, "fertig")
        r = c.post("/jobs", content=song.read_bytes())
        assert r.status_code == 507 and "voll" in r.json()["fehler"]
        assert len(c.get("/jobs").json()["jobs"]) == 1


def test_reserve_auf_der_karte_bleibt_frei(datei, song):
    anpassen(datei, reserve_gb=10 ** 6)
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:
        assert c.post("/jobs", content=song.read_bytes()).status_code == 507


def test_unterbrochener_auftrag_laeuft_nach_neustart_weiter(datei, lang):
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:
        kennung = senden(c, lang)
        warten(c, kennung, "läuft")
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:
        assert warten(c, kennung, "fertig", "fehler", frist=120)["status"] == "fertig"
