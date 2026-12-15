"""Gemeinsame Bibliothek für alle Geräte: Spuren (files), Sets (sets) und Aufnahmen (takes).

Je Eintrag liegt eine <id>.json und, falls vorhanden, der Ton als <id>.ton auf der Platte.
Jede Änderung bekommt eine fortlaufende Nummer (rev); ein Gerät fragt nur nach dem, was seit
seinem letzten Besuch neu ist. Bei zwei Ständen gewinnt der mit der späteren Änderungszeit.
Gelöschtes bleibt als Merkzettel ohne Ton stehen, sonst brächte es das nächste Gerät zurück.
"""
import json
import math
import os
import re
import secrets
import threading
import time
import wave
from pathlib import Path

from .lager import Unbekannt

ARTEN = ("files", "sets", "takes")
MIT_TON = ("files", "takes")
APP_RATE = 24000
MAX_META = 2_000_000
_KENNUNG = re.compile(r"[A-Za-z0-9_-]{1,80}")


def app_kennung(name, anzahl):
    """Dieselbe Kennung wie libSaveBuffer in index.html; sonst gäbe es jede Spur doppelt."""
    h = 0
    for z in name:
        code = ord(z) if ord(z) < 0x10000 else 0xD800 + ((ord(z) - 0x10000) >> 10)
        h = (h * 31 + code) & 0xFFFFFFFF
    ziffern = ""
    while h or not ziffern:
        h, rest = divmod(h, 36)
        ziffern = "0123456789abcdefghijklmnopqrstuvwxyz"[rest] + ziffern
    return f"f-{ziffern}-{math.floor(anzahl / APP_RATE * 100 + 0.5)}"


class Voll(Exception):
    """Der Ton passt nicht mehr in die Bibliothek."""


class Bibliothek:
    def __init__(self, daten, max_bytes=math.inf):
        self._wurzel = Path(daten) / "bibliothek"
        self._max = max_bytes
        self._schloss = threading.RLock()
        self._alle = {}
        for art in ARTEN:
            (self._wurzel / art).mkdir(parents=True, exist_ok=True)
            for datei in (self._wurzel / art).glob("*.json"):
                try:
                    e = json.loads(datei.read_text(encoding="utf-8"))
                    if (e["art"], e["id"]) == (art, datei.stem) and _KENNUNG.fullmatch(e["id"]) and e["rev"] > 0:
                        self._alle[art, e["id"]] = e
                except (ValueError, KeyError, TypeError, OSError):
                    continue  # unlesbar: liegen lassen, nichts löschen
        self._rev = max((e["rev"] for e in self._alle.values()), default=0)
        marke = self._wurzel / "kennung"
        if not marke.exists():
            marke.write_text(secrets.token_hex(8), encoding="ascii")
        self.kennung = marke.read_text(encoding="ascii")  # neue Karte, neue Kennung: Geräte gleichen dann alles neu ab

    @staticmethod
    def _pruefen(art, kennung):
        if art not in ARTEN or not isinstance(kennung, str) or not _KENNUNG.fullmatch(kennung):
            raise Unbekannt(kennung)
        return art, kennung

    def _pfad(self, e, endung):
        return self._wurzel / e["art"] / (e["id"] + endung)

    def _schreiben(self, e):
        e["rev"] = self._rev + 1
        ziel = self._pfad(e, ".json")
        neu = ziel.with_suffix(".neu")
        neu.write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")
        os.replace(neu, ziel)
        self._rev = e["rev"]
        self._alle[e["art"], e["id"]] = e
        return dict(e)

    def holen(self, art, kennung):
        with self._schloss:
            e = self._alle.get(self._pruefen(art, kennung))
            if e is None:
                raise Unbekannt(kennung)
            return dict(e)

    def seit(self, rev):
        with self._schloss:
            return self._rev, sorted((dict(e) for e in self._alle.values() if e["rev"] > rev), key=lambda e: e["rev"])

    def sichern(self, art, kennung, geaendert, meta):
        """Legt an oder ändert, wenn `geaendert` (Millisekunden) neuer ist. Liefert den Stand, der jetzt gilt."""
        schluessel = self._pruefen(art, kennung)
        if type(geaendert) is not int or not 0 < geaendert < 2 ** 53:
            raise ValueError("Änderungszeit fehlt oder ist unsinnig")
        if not isinstance(meta, dict) or len(json.dumps(meta, ensure_ascii=False).encode()) > MAX_META:
            raise ValueError("Angaben fehlen oder sind zu groß")
        with self._schloss:
            alt = self._alle.get(schluessel)
            if alt and geaendert <= alt["geaendert"]:
                return dict(alt)
            return self._schreiben({"art": art, "id": kennung, "geaendert": geaendert, "meta": meta,
                                    "ton": alt["ton"] if alt else None, "geloescht": False})

    def ton_ablegen(self, art, kennung, datei):
        """Übernimmt die fertig empfangene Datei."""
        with self._schloss:
            e = self.holen(art, kennung)
            if e["geloescht"] or art not in MIT_TON:
                raise Unbekannt(kennung)
            groesse = os.stat(datei).st_size
            self._platz(groesse - (e["ton"] or 0))
            e["ton"] = groesse
            os.replace(datei, self._pfad(e, ".ton"))
            return self._schreiben(e)

    def ton(self, art, kennung):
        e = self.holen(art, kennung)
        if e["ton"] is None:
            raise Unbekannt(kennung)
        return self._pfad(e, ".ton")

    def loeschen(self, art, kennung):
        with self._schloss:
            e = self.holen(art, kennung)
            if not e["geloescht"]:
                e.update(geaendert=max(int(time.time() * 1000), e["geaendert"]), meta={}, ton=None, geloescht=True)
                e = self._schreiben(e)
                self._pfad(e, ".ton").unlink(missing_ok=True)
            return e

    def _platz(self, mehr):
        if self.belegt() + mehr > self._max:
            raise Voll("Bibliothek auf dem Pi ist voll, bitte dort etwas löschen")

    def belegt(self):
        with self._schloss:
            return sum(e["ton"] or 0 for e in self._alle.values())

    def spur_uebernehmen(self, song, spur, wav):
        """Legt eine fertig getrennte Spur (24 kHz mono) so ab, als hätte die App sie gespeichert."""
        with wave.open(str(wav)) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (APP_RATE, 1, 2):
                raise ValueError("Spur hat nicht das Format der App")
            anzahl, daten = w.getnframes(), w.readframes(w.getnframes())
        name = f"{song}_{spur}"
        kennung = app_kennung(name, anzahl)
        with self._schloss:
            alt = self._alle.get(("files", kennung))
            if alt and alt["ton"] is not None:
                return dict(alt)  # schon da, vielleicht mit eigenem Namen
            self._platz(len(daten))
            # 1 = schwächster Stand: Ein Name, den ein Gerät vergeben hat, geht immer vor.
            self.sichern("files", kennung, alt["geaendert"] + 1 if alt else 1,
                         alt["meta"] if alt and alt["meta"] else
                         {"name": name, "file": name, "dur": anzahl / APP_RATE, "bpm": 0, "size": len(daten),
                          "created": int(time.time() * 1000)})
            zwischen = self._wurzel / "files" / f"{kennung}.neu"
            zwischen.write_bytes(daten)
            return self.ton_ablegen("files", kennung, zwischen)
