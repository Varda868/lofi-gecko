import os
import time

import pytest

from lofi_stems.lager import Lager, Unbekannt, name_saeubern


@pytest.fixture
def lager(tmp_path):
    return Lager(tmp_path / "daten")


def test_neuer_auftrag_wartet_und_ist_wiederzufinden(lager):
    a = lager.anlegen("Mein Song.mp3")
    assert lager.holen(a["id"])["status"] == "wartet"
    assert lager.holen(a["id"])["name"] == "Mein Song.mp3"


def test_auftraege_ueberleben_einen_neustart(tmp_path):
    a = Lager(tmp_path).anlegen("ลาก่อนดอนอีดำ.mp3")
    assert Lager(tmp_path).holen(a["id"])["name"] == "ลาก่อนดอนอีดำ.mp3"


def test_laufender_auftrag_wartet_nach_neustart_wieder(tmp_path):
    a = Lager(tmp_path).anlegen("x.mp3")
    Lager(tmp_path).aendern(a["id"], status="läuft", fortschritt=40)
    neu = Lager(tmp_path, neustart=True).holen(a["id"])
    assert (neu["status"], neu["fortschritt"]) == ("wartet", 0)


@pytest.mark.parametrize("kennung", ["../../etc/passwd", "..", "", "ABCDEF0123456789", "a" * 15, "a" * 17, "a" * 15 + "/"])
def test_fremde_kennungen_werden_abgelehnt(lager, kennung):
    with pytest.raises(Unbekannt):
        lager.holen(kennung)
    with pytest.raises(Unbekannt):
        lager.loeschen(kennung)


def test_loeschen_entfernt_nur_diesen_auftrag(lager):
    a, b = lager.anlegen("a.mp3"), lager.anlegen("b.mp3")
    ordner = lager.ordner(a["id"])
    (ordner / "drums.full.wav").write_bytes(b"x")
    lager.loeschen(a["id"])
    assert [j["id"] for j in lager.alle()] == [b["id"]]
    assert not ordner.exists() and lager.ordner(b["id"]).exists()


def test_reihenfolge_ist_wer_zuerst_kommt(lager):
    ids = [lager.anlegen(f"{i}.mp3")["id"] for i in range(5)]
    assert [j["id"] for j in lager.alle()] == ids
    assert lager.naechster()["id"] == ids[0]


def test_aufraeumen_ist_ohne_frist_aus(lager):
    a = lager.anlegen("alt.mp3")
    lager.aendern(a["id"], status="fertig", beendet=time.time() - 400 * 86400)
    assert lager.aufraeumen(0) == []
    assert len(lager.alle()) == 1


def test_aufraeumen_trifft_nur_alte_fertige(lager):
    alt, neu, wartet = (lager.anlegen(n)["id"] for n in ("alt", "neu", "wartet"))
    lager.aendern(alt, status="fertig", beendet=time.time() - 8 * 86400)
    lager.aendern(neu, status="fertig", beendet=time.time() - 6 * 86400)
    assert lager.aufraeumen(7) == [alt]
    assert {j["id"] for j in lager.alle()} == {neu, wartet}


def test_belegter_platz_zaehlt_alle_dateien(lager):
    a = lager.anlegen("a.mp3")
    vorher = lager.belegt()
    (lager.ordner(a["id"]) / "eingang").write_bytes(b"x" * 5000)
    assert lager.belegt() - vorher == 5000


@pytest.mark.parametrize("roh,sauber", [
    ("C:\\Musik\\Song.mp3", "Song.mp3"), ("../../x.mp3", "x.mp3"), ("a\r\nb\x00.mp3", "ab.mp3"),
    ("", "Song"), ("...", "Song"), ("ลาก่อน.mp3", "ลาก่อน.mp3")])
def test_namen_werden_gesaeubert(roh, sauber):
    assert name_saeubern(roh) == sauber


def test_sehr_lange_namen_werden_gekuerzt():
    assert len(name_saeubern("x" * 500 + ".mp3")) <= 120


def test_kaputte_auftragsdatei_legt_das_lager_nicht_lahm(tmp_path):
    l = Lager(tmp_path)
    gut = l.anlegen("gut.mp3")["id"]
    schlecht = l.anlegen("schlecht.mp3")["id"]
    (l.ordner(schlecht) / "auftrag.json").write_text("{kaputt", encoding="utf-8")
    assert [j["id"] for j in Lager(tmp_path).alle()] == [gut]
    assert l.ordner(schlecht).exists()
