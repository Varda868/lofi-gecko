from lofi_stems.passwort import Pruefer, hash_bilden


def test_richtiges_passwort_wird_erkannt():
    assert Pruefer(hash_bilden("Khaen und Phin")).stimmt("Khaen und Phin")


def test_falsches_passwort_wird_abgelehnt():
    p = Pruefer(hash_bilden("Khaen und Phin"))
    assert not p.stimmt("khaen und phin")
    assert not p.stimmt("")


def test_hash_verraet_das_passwort_nicht_und_ist_jedes_mal_anders():
    a, b = hash_bilden("geheim"), hash_bilden("geheim")
    assert "geheim" not in a
    assert a != b


def test_umlaute_und_thai_gehen():
    assert Pruefer(hash_bilden("Glück ลาก่อน")).stimmt("Glück ลาก่อน")


def test_ohne_gesetzten_hash_kommt_niemand_hinein():
    assert not Pruefer("").stimmt("")
    assert not Pruefer("").stimmt("irgendwas")


def test_nach_vielen_fehlversuchen_ist_kurz_gesperrt():
    uhr = [1000.0]
    p = Pruefer(hash_bilden("geheim"), versuche=3, sperre_s=60, uhr=lambda: uhr[0])
    for _ in range(3):
        assert not p.stimmt("falsch")
    assert p.gesperrt()
    uhr[0] += 61
    assert not p.gesperrt()
    assert p.stimmt("geheim")


def test_wer_schon_angemeldet_ist_wird_von_fremden_fehlversuchen_nicht_ausgesperrt():
    p = Pruefer(hash_bilden("geheim"), versuche=2, sperre_s=60)
    assert p.stimmt("geheim")
    p.stimmt("falsch"), p.stimmt("falsch")
    assert p.gesperrt()
    assert p.stimmt("geheim")
