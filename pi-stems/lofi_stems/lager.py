"""Aufträge auf der Platte: je Auftrag ein Ordner mit auftrag.json und den Tondateien."""
import json
import os
import re
import secrets
import shutil
import threading
import time
import unicodedata
from pathlib import Path

_KENNUNG = re.compile(r"[0-9a-f]{16}")


class Unbekannt(KeyError):
    """Auftrag oder Spur gibt es nicht."""


def name_saeubern(roh):
    """Nur zur Anzeige; Dateipfade entstehen nie aus diesem Namen."""
    name = unicodedata.normalize("NFC", str(roh)).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(z for z in name if unicodedata.category(z)[0] != "C").strip(" .")
    return name[:120] or "Song"


def songname(name):
    """Ohne Endung, genau wie stemBase in index.html."""
    return re.sub(r"\.[^.]+\Z", "", name)


class Lager:
    def __init__(self, daten, neustart=False):
        self._wurzel = Path(daten) / "auftraege"
        self._wurzel.mkdir(parents=True, exist_ok=True)
        self._schloss = threading.RLock()
        self._alle = {}
        for datei in self._wurzel.glob("*/auftrag.json"):
            try:
                a = json.loads(datei.read_text(encoding="utf-8"))
                if a["id"] == datei.parent.name and _KENNUNG.fullmatch(a["id"]):
                    self._alle[a["id"]] = a
            except (ValueError, KeyError, TypeError, OSError):
                continue  # unlesbar: Ordner liegen lassen, nichts löschen
        if neustart:
            for a in list(self._alle.values()):
                if a["status"] == "läuft":
                    self.aendern(a["id"], status="wartet", fortschritt=0, restzeit=None, hinweis=None)

    def ordner(self, kennung):
        if not isinstance(kennung, str) or not _KENNUNG.fullmatch(kennung) or kennung not in self._alle:
            raise Unbekannt(kennung)
        return self._wurzel / kennung

    def anlegen(self, name, eingang=None):
        """`eingang` ist die fertig empfangene Datei; sie liegt im Ordner, bevor der Auftrag sichtbar wird."""
        with self._schloss:
            kennung = secrets.token_hex(8)
            nummer = max((a["nummer"] for a in self._alle.values()), default=0) + 1
            a = {"id": kennung, "nummer": nummer, "name": name_saeubern(name), "status": "wartet",
                 "fortschritt": 0, "restzeit": None, "hinweis": None, "fehler": None, "dauer": None, "spuren": [],
                 "angelegt": time.time(), "beendet": None}
            (self._wurzel / kennung).mkdir()
            if eingang:
                os.replace(eingang, self._wurzel / kennung / "eingang")
            self._alle[kennung] = a
            self._sichern(a)
            return dict(a)

    def _sichern(self, a):
        ziel = self._wurzel / a["id"] / "auftrag.json"
        neu = ziel.with_suffix(".neu")
        neu.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(neu, ziel)

    def holen(self, kennung):
        with self._schloss:
            self.ordner(kennung)
            return dict(self._alle[kennung])

    def aendern(self, kennung, sichern=True, **felder):
        with self._schloss:
            self.ordner(kennung)
            self._alle[kennung].update(felder)
            if sichern:
                self._sichern(self._alle[kennung])

    def alle(self):
        with self._schloss:
            return [dict(a) for a in sorted(self._alle.values(), key=lambda a: a["nummer"])]

    def naechster(self):
        return next((a for a in self.alle() if a["status"] == "wartet"), None)

    def loeschen(self, kennung):
        with self._schloss:
            ordner = self.ordner(kennung)
            shutil.rmtree(ordner)
            del self._alle[kennung]

    def aufraeumen(self, tage):
        """Fertige und gescheiterte Aufträge nach `tage` Tagen löschen; 0 = aus."""
        if not tage or tage <= 0:
            return []
        grenze = time.time() - tage * 86400
        alt = [a["id"] for a in self.alle()
               if a["status"] in ("fertig", "fehler") and a["beendet"] and a["beendet"] < grenze]
        for kennung in alt:
            self.loeschen(kennung)
        return alt

    def belegt(self):
        return sum(f.stat().st_size for f in self._wurzel.rglob("*") if f.is_file())
