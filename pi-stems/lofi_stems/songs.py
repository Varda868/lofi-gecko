"""Song-Ablage: ganze Songs bleiben auf dem Pi, die App wählt daraus Stücke zum Trennen.

Je Song ein Ordner songs/<id>/ mit eingang (die hochgeladene Datei), song.json und huelle.bin
(Lautstärke-Hülle: 100 Spitzenwerte je Sekunde, je 1 Byte). Pfade entstehen nie aus Namen oder Anfragen.
"""
import io
import json
import math
import os
import secrets
import shutil
import subprocess
import threading
import time
import wave
from pathlib import Path

import numpy as np

from .lager import Unbekannt, _KENNUNG, name_saeubern
from .trennen import FORMATE

HUELLE_RATE, JE_WERT = 4800, 48      # 48 Abtastwerte bei 4,8 kHz = 10 ms je Hüllenwert
TON_RATE, TON_MAX = 24000, 30        # Hörprobe: mono, höchstens 30 s
STUECK_RATE, STUECK_MIN = 44100, 1   # Stück zum Trennen: stereo, mindestens 1 s
MAX_WERTE = 4000


class Abgelehnt(Exception):
    """Meldung, die so in der App stehen darf."""


def zeit_text(sekunden):
    """m:ss, abgerundet (gleiche Regel wie mmss in schnitt.js)."""
    s = int(math.floor(sekunden))
    return f"{s // 60}:{s % 60:02d}"


def _zahl(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise Abgelehnt("Zeitangabe ist keine Zahl")
    return float(x)


class Songs:
    def __init__(self, daten, einst):
        self._wurzel = Path(daten) / "songs"
        self._wurzel.mkdir(parents=True, exist_ok=True)
        self._einst = einst
        self._schloss = threading.RLock()
        self._alle = {}
        for rest in self._wurzel.glob("*.neu"):    # halb angelegte Songs von vor einem Neustart
            shutil.rmtree(rest, ignore_errors=True)
        for datei in self._wurzel.glob("*/song.json"):
            try:
                s = json.loads(datei.read_text(encoding="utf-8"))
                if s["id"] == datei.parent.name and _KENNUNG.fullmatch(s["id"]):
                    self._alle[s["id"]] = s
            except (ValueError, KeyError, TypeError, OSError):
                continue  # unlesbar: liegen lassen, nichts löschen

    def _ordner(self, kennung):
        if not isinstance(kennung, str) or not _KENNUNG.fullmatch(kennung) or kennung not in self._alle:
            raise Unbekannt(kennung)
        return self._wurzel / kennung

    def _ffmpeg(self, *mitte):
        return [self._einst.ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", "file",
                "-format_whitelist", FORMATE, *mitte]

    def anlegen(self, name, eingang):
        """Prüft den Song und legt ihn ab; `eingang` wird dabei verschoben. Bei Fehler bleibt nichts liegen."""
        grenze = self._einst.max_song_minuten * 60
        lauf = subprocess.Popen(self._ffmpeg("-i", str(eingang), "-map", "0:a:0", "-t", str(grenze + 1),
                                             "-ac", "1", "-ar", str(HUELLE_RATE), "-f", "s16le", "-"),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        werte, rest, anzahl = [], np.zeros(0, np.int32), 0
        with lauf.stdout:
            while block := lauf.stdout.read(JE_WERT * 2 * 4096):
                d = np.concatenate([rest, np.abs(np.frombuffer(block[:len(block) // 2 * 2], "<i2").astype(np.int32))])
                anzahl += len(block) // 2
                voll = len(d) // JE_WERT * JE_WERT
                werte.append(d[:voll].reshape(-1, JE_WERT).max(axis=1))
                rest = d[voll:]
        if lauf.wait() or anzahl < HUELLE_RATE // 10:
            raise Abgelehnt("kein lesbarer Ton in der Datei")
        dauer = anzahl / HUELLE_RATE
        if dauer > grenze:
            raise Abgelehnt(f"Song ist länger als {self._einst.max_song_minuten:g} Minuten")
        if len(rest):
            werte.append(rest.max(keepdims=True))
        spitzen = np.concatenate(werte)
        huelle = np.minimum(255, (spitzen * 255 + 32766) // 32767).astype(np.uint8)

        with self._schloss:
            kennung = secrets.token_hex(8)
            neu = self._wurzel / (kennung + ".neu")
            try:
                neu.mkdir()
                groesse = Path(eingang).stat().st_size
                os.replace(eingang, neu / "eingang")
                (neu / "huelle.bin").write_bytes(huelle.tobytes())
                s = {"id": kennung, "name": name_saeubern(name), "dauer": dauer, "groesse": groesse,
                     "angelegt": time.time()}
                (neu / "song.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
                os.replace(neu, self._wurzel / kennung)
            except BaseException:
                shutil.rmtree(neu, ignore_errors=True)
                raise
            self._alle[kennung] = s
            return dict(s)

    def alle(self):
        with self._schloss:
            return [dict(s) for s in sorted(self._alle.values(), key=lambda s: s["angelegt"], reverse=True)]

    def holen(self, kennung):
        with self._schloss:
            self._ordner(kennung)
            return dict(self._alle[kennung])

    def loeschen(self, kennung):
        with self._schloss:
            ordner = self._ordner(kennung)
            shutil.rmtree(ordner)
            del self._alle[kennung]

    def belegt(self):
        return sum(f.stat().st_size for f in self._wurzel.rglob("*") if f.is_file())

    def huelle(self, kennung, von, bis, n):
        s = self.holen(kennung)
        von, bis = _zahl(von), _zahl(bis)
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_WERTE:
            raise Abgelehnt(f"n muss zwischen 1 und {MAX_WERTE} liegen")
        if not 0 <= von < bis <= s["dauer"]:
            raise Abgelehnt("Bereich liegt nicht im Song")
        alle = np.frombuffer((self._ordner(kennung) / "huelle.bin").read_bytes(), np.uint8)
        a = min(int(von * 100), len(alle) - 1)
        b = max(a + 1, min(len(alle), math.ceil(bis * 100)))
        teil, m = alle[a:b], b - a
        if m <= n:   # zu wenige Werte: jeden passend oft wiederholen
            return teil[np.arange(n) * m // n].tobytes()
        return np.maximum.reduceat(teil, np.arange(n) * m // n).tobytes()

    def _lesen(self, kennung, von, laenge, kanaele, rate, ziel):
        """Schreibt genau round(laenge·rate) Abtastwerte ab `von` als WAV nach `ziel` (Datei oder BytesIO)."""
        soll = round(laenge * rate)
        lauf = subprocess.Popen(self._ffmpeg("-ss", f"{von:.4f}", "-i", str(self._ordner(kennung) / "eingang"),
                                             "-map", "0:a:0", "-t", f"{laenge + 0.1:.4f}", "-ac", str(kanaele),
                                             "-ar", str(rate), "-f", "s16le", "-"),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        rahmen, fertig = 2 * kanaele, 0
        try:
            with wave.open(ziel, "wb") as w:
                w.setnchannels(kanaele)
                w.setsampwidth(2)
                w.setframerate(rate)
                while fertig < soll and (block := lauf.stdout.read(rahmen * 8192)):
                    block = block[:min(len(block) // rahmen, soll - fertig) * rahmen]
                    w.writeframes(block)
                    fertig += len(block) // rahmen
                if not fertig:
                    raise Abgelehnt("kein lesbarer Ton in der Datei")
                w.writeframes(bytes((soll - fertig) * rahmen))   # am Ende fehlende Stille auffüllen
        finally:
            lauf.stdout.close()   # genug gelesen: ffmpeg nicht weiterschreiben lassen
            if lauf.poll() is None:
                lauf.kill()
            lauf.wait()

    def ton(self, kennung, von, dauer):
        """Hörprobe: höchstens 30 s ab `von`, WAV mono 24 kHz 16 Bit."""
        s = self.holen(kennung)
        von, dauer = _zahl(von), _zahl(dauer)
        if not 0 < dauer <= TON_MAX:
            raise Abgelehnt(f"Hörprobe darf höchstens {TON_MAX} Sekunden lang sein")
        if not 0 <= von < s["dauer"]:
            raise Abgelehnt("Stelle liegt nicht im Song")
        puffer = io.BytesIO()
        self._lesen(kennung, von, min(dauer, s["dauer"] - von), 1, TON_RATE, puffer)
        return puffer.getvalue()

    def stueck(self, kennung, von, bis, ziel):
        """Stück von `von` bis `bis` als WAV stereo 44,1 kHz nach `ziel` (eigene Kopie für den Auftrag)."""
        s = self.holen(kennung)
        von, bis = _zahl(von), _zahl(bis)
        if not 0 <= von < bis <= s["dauer"]:
            raise Abgelehnt("Stück liegt nicht im Song")
        if bis - von < STUECK_MIN:
            raise Abgelehnt("Stück ist kürzer als 1 Sekunde")
        if bis - von > self._einst.max_minuten * 60:
            raise Abgelehnt(f"Stück ist länger als {self._einst.max_minuten:g} Minuten")
        try:
            self._lesen(kennung, von, bis - von, 2, STUECK_RATE, str(ziel))
        except BaseException:
            Path(ziel).unlink(missing_ok=True)
            raise
