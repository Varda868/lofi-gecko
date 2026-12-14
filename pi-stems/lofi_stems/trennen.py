"""Einen Song in sechs Spuren trennen. Läuft als eigener Prozess, damit der RAM danach wieder frei ist.

Ablauf wie in demucs-onnx (MIT, StemSplit): Abschnitte von 7,8 s, ein Viertel Überlappung,
dreieckiges Überblenden. Anders als dort wird laufend auf die Platte geschrieben.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from . import SPUREN
from .einstellungen import laden
from .geraet import temperatur

RATE, APP_RATE = 44100, 24000
ABSCHNITT = 343980           # fest im Modell
UEBERLAPP = ABSCHNITT // 4
SCHRITT = ABSCHNITT - UEBERLAPP
LEER = 0.003                 # gleicher Schwellwert wie in der App
FORMATE = "mp3,wav,flac,ogg,aac,mov,matroska,aiff"  # keine Wiedergabelisten: die könnten andere Dateien öffnen


class Fehler(Exception):
    """Meldung, die so in der App stehen darf."""


def _entpacken(ordner, einst):
    ziel = ordner / "ton.tmp"
    lauf = subprocess.run(
        [einst.ffmpeg, "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file", "-format_whitelist", FORMATE,
         "-i", str(ordner / "eingang"), "-map", "0:a:0", "-t", str(einst.max_minuten * 60 + 1),
         "-f", "s16le", "-ac", "2", "-ar", str(RATE), str(ziel)],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    laenge = ziel.stat().st_size // 4 if ziel.exists() else 0
    if lauf.returncode or laenge < RATE // 10:
        raise Fehler("kein lesbarer Ton in der Datei")
    if laenge > einst.max_minuten * 60 * RATE:
        raise Fehler(f"Song ist länger als {einst.max_minuten:g} Minuten")
    return np.memmap(ziel, dtype="<i2", mode="r", shape=(laenge, 2))


def _sitzung(einst):
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads, o.inter_op_num_threads = einst.threads, 1
    # Mit Optimierung braucht das Modell beim Laden rund 5 GB RAM und wird auf dem Pi nicht schneller.
    o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    o.enable_cpu_mem_arena = o.enable_mem_pattern = False
    return ort.InferenceSession(einst.modell, o, providers=["CPUExecutionProvider"])


def _abkuehlen(einst, melden):
    t = temperatur()
    if not einst.max_temp or t is None or t < einst.max_temp:
        return
    melden(hinweis=f"Pause zum Abkühlen ({t:.0f} °C)")
    while (temperatur() or 0) > einst.max_temp - 8:
        time.sleep(5)
    melden(hinweis=None)


def _rechnen(ton, ordner, einst, melden):
    """Schreibt je Spur <spur>.tmp (Stereo, 16 Bit, halbe Lautstärke als Reserve)."""
    sitzung = _sitzung(einst)
    ein, aus = sitzung.get_inputs()[0].name, sitzung.get_outputs()[0].name
    laenge = len(ton)
    anzahl = max(1, -(-laenge // SCHRITT))
    fenster = np.ones(ABSCHNITT, np.float32)
    fenster[:UEBERLAPP] = np.linspace(0, 1, UEBERLAPP, dtype=np.float32)
    fenster[-UEBERLAPP:] = fenster[:UEBERLAPP][::-1]
    puffer = np.zeros((len(SPUREN), 2, ABSCHNITT), np.float32)
    gewicht = np.zeros(ABSCHNITT, np.float32)
    spitze, quadrate = 0.0, np.zeros(len(SPUREN))
    dateien = [open(ordner / f"{s}.tmp", "wb") for s in SPUREN]
    beginn = time.monotonic()
    try:
        for i in range(anzahl):
            _abkuehlen(einst, melden)
            von, bis = i * SCHRITT, min(i * SCHRITT + ABSCHNITT, laenge)
            x = np.zeros((1, 2, ABSCHNITT), np.float32)
            x[0, :, :bis - von] = ton[von:bis].T / 32768.0
            puffer += sitzung.run([aus], {ein: x})[0][0] * fenster
            gewicht += fenster
            n = bis - von if i == anzahl - 1 else SCHRITT
            fertig = puffer[:, :, :n] / np.maximum(gewicht[:n], 1e-8)
            spitze = max(spitze, float(np.abs(fertig).max()))
            quadrate += np.square(fertig.mean(1), dtype=np.float64).sum(1)
            for datei, spur in zip(dateien, fertig):
                datei.write(np.clip(spur.T * 16384, -32768, 32767).astype("<i2").tobytes())
            for feld in (puffer, gewicht):
                feld[..., :UEBERLAPP] = feld[..., SCHRITT:].copy()
                feld[..., UEBERLAPP:] = 0
            je = (time.monotonic() - beginn) / (i + 1)
            melden(fortschritt=1 + round(96 * (i + 1) / anzahl), restzeit=round(je * (anzahl - i - 1)))
    finally:
        for datei in dateien:
            datei.close()
    return spitze, np.sqrt(quadrate / laenge)


def _abmischen(ordner, einst, gain):
    for s in SPUREN:
        roh = ordner / f"{s}.tmp"
        lauf = subprocess.run(
            [einst.ffmpeg, "-nostdin", "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "2", "-i", str(roh),
             "-af", f"volume={2 * gain:.6f}", "-c:a", "pcm_s16le", str(ordner / f"{s}.full.wav"),
             "-af", f"volume={2 * gain:.6f}", "-ac", "1", "-ar", str(APP_RATE), "-c:a", "pcm_s16le",
             str(ordner / f"{s}.app.wav")], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if lauf.returncode:
            raise Fehler("Spuren konnten nicht gespeichert werden")


def verarbeiten(ordner, einst, melden=lambda **f: None):
    ordner = Path(ordner)
    ton = None
    try:
        ton = _entpacken(ordner, einst)
        dauer = len(ton) / RATE
        melden(dauer=round(dauer, 2), fortschritt=1, restzeit=None)
        spitze, pegel = _rechnen(ton, ordner, einst, melden)
        gain = min(1.0, 1 / spitze) if spitze > 0 else 1.0
        _abmischen(ordner, einst, gain)
        return {"dauer": round(dauer, 2), "gain": round(gain, 4),
                "spuren": [{"name": s, "empty": bool(p < LEER), "pegel": round(float(p), 5)}
                           for s, p in zip(SPUREN, pegel)]}
    finally:
        if ton is not None:
            ton._mmap.close()
        for rest in ordner.glob("*.tmp"):
            rest.unlink()


def _grenzen(einst):
    """Auf dem Pi ist die Speichergrenze von systemd (MemoryMax) wirkungslos: cgroup_disable=memory."""
    if os.name != "posix":
        return
    import resource
    b = einst.max_ram_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_DATA, (b, b))
    os.nice(19)
    Path("/proc/self/oom_score_adj").write_text("1000")  # im Notfall trifft es diesen Prozess zuerst


def main(argv):
    ordner, einst = Path(argv[0]), laden(argv[1])
    sys.stdout.reconfigure(encoding="utf-8")
    sagen = lambda **f: print(json.dumps(f, ensure_ascii=False), flush=True)
    try:
        _grenzen(einst)
        sagen(ergebnis=verarbeiten(ordner, einst, sagen))
        return 0
    except Fehler as e:
        sagen(fehler=str(e))
    except MemoryError:
        sagen(fehler="zu wenig Arbeitsspeicher auf dem Pi")
    except Exception as e:  # Einzelheiten ins Protokoll, in die App nur eine kurze Meldung
        print(f"{type(e).__name__}: {e}", file=sys.stderr, flush=True)
        sagen(fehler="Trennung ist gescheitert, Einzelheiten stehen im Protokoll auf dem Pi")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
