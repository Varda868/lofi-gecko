import json

import numpy as np
from conftest import wav_schreiben
from starlette.testclient import TestClient
from test_dienst import APP, anpassen, c, datei, senden, warten  # noqa: F401

from lofi_stems.bibliothek import app_kennung
from lofi_stems.dienst import app_bauen

F = "/bib/files/f-abc12-20250"


def eintragen(c, weg=F, geaendert=1000, **meta):
    return c.put(weg, json={"geaendert": geaendert, "meta": meta})


def test_ohne_schluessel_geht_nichts(c):
    eintragen(c)
    for art, weg in (("GET", "/bib"), ("PUT", F), ("DELETE", F), ("GET", F + "/ton"), ("PUT", F + "/ton")):
        assert c.request(art, weg, headers={"X-Lofi-Key": "falsch"}).status_code in (401, 429)


def test_eintrag_hin_und_zurueck(c):
    assert eintragen(c, name="ลาก่อน").json()["rev"] == 1
    assert c.put(F + "/ton", content=b"\x01\x02" * 50).json()["ton"] == 100
    b = c.get("/bib").json()
    assert (b["rev"], b["alles"], len(b["eintraege"])) == (2, True, 1)
    assert b["eintraege"][0]["meta"] == {"name": "ลาก่อน"} and b["eintraege"][0]["id"] == "f-abc12-20250"
    r = c.get(F + "/ton")
    assert (r.content, r.headers["content-type"]) == (b"\x01\x02" * 50, "application/octet-stream")


def test_nur_neues_seit_dem_letzten_besuch(c):
    eintragen(c)
    b = c.get("/bib").json()
    eintragen(c, "/bib/sets/set-1")
    neu = c.get("/bib", params={"seit": b["rev"], "bib": b["bib"]}).json()
    assert neu["alles"] is False and [e["id"] for e in neu["eintraege"]] == ["set-1"]


def test_andere_bibliothek_liefert_alles(c):
    """Neue Karte im Pi: die alte Nummer sagt dann nichts mehr."""
    eintragen(c)
    b = c.get("/bib", params={"seit": 99, "bib": "eine-andere"}).json()
    assert b["alles"] is True and len(b["eintraege"]) == 1


def test_nummer_aus_der_zukunft_liefert_alles(c):
    """Bibliothek aus einer älteren Sicherung: Kennung gleich, Zähler kleiner."""
    eintragen(c)
    kennung = c.get("/bib").json()["bib"]
    assert c.get("/bib", params={"seit": 99, "bib": kennung}).json()["alles"] is True


def test_ausschnitt_zum_probehoeren(c):
    eintragen(c)
    c.put(F + "/ton", content=bytes(range(200)))
    r = c.get(F + "/ton", headers={"Range": "bytes=10-19"})
    assert (r.status_code, r.content) == (206, bytes(range(10, 20)))


def test_vorabfrage_des_browsers_erlaubt_schreiben_und_ausschnitt(c):
    r = c.options(F, headers={"Origin": APP, "Access-Control-Request-Method": "PUT"})
    assert "PUT" in r.headers["access-control-allow-methods"]
    assert "Range" in r.headers["access-control-allow-headers"]


def test_loeschen(c):
    eintragen(c)
    c.put(F + "/ton", content=b"1234")
    assert c.delete(F).json()["geloescht"] is True
    assert c.get(F + "/ton").status_code == 404
    assert eintragen(c).json()["geloescht"] is True    # alter Stand eines anderen Geräts
    assert c.put(F + "/ton", content=b"1234").status_code == 404


def test_unsinn_wird_abgelehnt(c):
    for inhalt in (b"", b"{", b"[]", b"null", b'{"geaendert": 1}', b'{"geaendert": "x", "meta": {}}', b"\xff"):
        assert c.put(F, content=inhalt).status_code == 400, inhalt
    assert c.put(F, content=b'{"geaendert":1,"meta":{"x":"' + b"y" * 2_200_000 + b'"}}').status_code == 413
    for weg in ("/bib/files/..%2fx", "/bib/jobs/x", "/bib/files/a.json", "/bib/files/" + "x" * 81):
        assert eintragen(c, weg).status_code == 404, weg
    assert c.put("/bib/sets/set-1/ton", content=b"x").status_code == 404
    assert c.get("/bib", params={"seit": "abc"}).status_code == 400
    assert c.get("/bib").json()["eintraege"] == []


def test_grenzen_fuer_den_ton(datei, tmp_path):  # noqa: F811
    anpassen(datei, max_mb=0.001, bibliothek_gb=0.0000015)
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:  # noqa: F811
        eintragen(c)
        eintragen(c, "/bib/takes/take-1")
        assert c.put(F + "/ton", content=b"").status_code == 400
        assert c.put(F + "/ton", content=b"x" * 1001).status_code == 413
        assert c.put(F + "/ton", content=b"x" * 1000).status_code == 200
        r = c.put("/bib/takes/take-1/ton", content=b"x" * 1000)
        assert r.status_code == 507 and "Bibliothek" in r.json()["fehler"]
        assert list((tmp_path / "daten/annahme").iterdir()) == []


def test_getrennter_song_steht_in_der_bibliothek(c, song):
    kennung = senden(c, song, "ลาก่อน.wav")
    j = warten(c, kennung, "fertig", "fehler")
    e = {x["id"]: x for x in c.get("/bib").json()["eintraege"]}
    spuren = {s["name"]: s["bib"] for s in j["spuren"]}
    assert spuren["guitar"] is None and spuren["piano"] is None    # leere Spuren bleiben draußen
    assert spuren["vocals"] == app_kennung("ลาก่อน_vocals", 480000)
    assert set(e) == {k for k in spuren.values() if k} and len(e) == 4
    pcm = np.frombuffer(c.get(f"/bib/files/{spuren['drums']}/ton").content, "<i2")
    assert len(pcm) == 480000 and abs(pcm).max() > 1000
    c.delete(f"/jobs/{kennung}")
    assert c.get(f"/bib/files/{spuren['drums']}/ton").status_code == 200


def test_fruehere_auftraege_werden_einmal_uebernommen(datei, song):  # noqa: F811
    def ruf():
        return TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"})
    with ruf() as c:  # noqa: F811
        kennung = senden(c, song)
        warten(c, kennung, "fertig")
    daten = json.loads(datei.read_text(encoding="utf-8"))["daten"]
    auftrag = f"{daten}/auftraege/{kennung}/auftrag.json"
    alt = json.loads(open(auftrag, encoding="utf-8").read())
    for s in alt["spuren"]:
        s.pop("bib", None)                                   # so sah ein Auftrag in 1.7.0 aus
    open(auftrag, "w", encoding="utf-8").write(json.dumps(alt))
    import shutil
    shutil.rmtree(f"{daten}/bibliothek")
    with ruf() as c:  # noqa: F811
        warten_auf(lambda: len(c.get("/bib").json()["eintraege"]) == 4)
        for e in c.get("/bib").json()["eintraege"]:
            c.delete(f"/bib/files/{e['id']}")
    with ruf() as c:  # noqa: F811
        import time
        time.sleep(0.5)
        assert all(e["geloescht"] for e in c.get("/bib").json()["eintraege"])


def warten_auf(bedingung, frist=10):
    import time
    ende = time.time() + frist
    while not bedingung():
        assert time.time() < ende
        time.sleep(0.05)


def test_volle_bibliothek_verdirbt_den_auftrag_nicht(datei, song):  # noqa: F811
    anpassen(datei, bibliothek_gb=0)
    with TestClient(app_bauen(datei), headers={"X-Lofi-Key": "geheim"}) as c:  # noqa: F811
        j = warten(c, senden(c, song), "fertig", "fehler")
        assert j["status"] == "fertig" and all(s["bib"] is None for s in j["spuren"])
        assert c.get(f"/jobs/{j['id']}/stems/vocals").status_code == 200


def test_auskunft_nennt_die_bibliothek(c):
    eintragen(c)
    c.put(F + "/ton", content=b"x" * 1000)
    p = c.get("/ping").json()
    assert p["bibliothek"] == {"eintraege": 1, "belegt_gb": 0.0, "grenze_gb": 10}
