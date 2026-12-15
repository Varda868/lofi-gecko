"""Arbeitet Aufträge nacheinander ab, jeden in einem eigenen Prozess."""
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from .lager import Unbekannt, songname

log = logging.getLogger("lofi_stems")


class Warteschlange(threading.Thread):
    def __init__(self, lager, einst, datei, bibliothek):
        super().__init__(name="warteschlange", daemon=True)
        self._lager, self._einst, self._datei, self._bibliothek = lager, einst, str(datei), bibliothek
        self._schloss = threading.Lock()
        self._wecker = threading.Event()
        self._ende = False
        self._laufend = self._prozess = None

    def wecken(self):
        self._wecker.set()

    def run(self):
        geraeumt = 0.0
        for a in self._lager.alle():  # fertig geworden, bevor es die Bibliothek gab
            if a["status"] == "fertig" and any("bib" not in s for s in a["spuren"]) and not self._ende:
                try:
                    self._lager.aendern(a["id"], spuren=self._uebernehmen(a["id"], a["spuren"]))
                except Unbekannt:
                    pass  # gerade gelöscht
        while not self._ende:
            if time.monotonic() - geraeumt > 3600 or not geraeumt:
                geraeumt = time.monotonic()
                for kennung in self._lager.aufraeumen(self._einst.aufraeumen_tage):
                    log.info("Auftrag %s nach Ablauf der Frist gelöscht", kennung)
            self._wecker.clear()
            naechster = self._lager.naechster()
            if naechster:
                try:
                    self._bearbeiten(naechster["id"])
                except Exception:
                    log.exception("Auftrag %s", naechster["id"])
                    self._abschliessen(naechster["id"], None, "interner Fehler, siehe Protokoll auf dem Pi")
            else:
                self._wecker.wait(60)

    def _bearbeiten(self, kennung):
        with self._schloss:
            try:
                ordner = self._lager.ordner(kennung)
            except Unbekannt:
                return  # gerade gelöscht
            if self._ende:
                return
            self._lager.aendern(kennung, status="läuft", fortschritt=0)
            paket = str(Path(__file__).resolve().parents[1])
            self._prozess = subprocess.Popen(
                [sys.executable, "-m", "lofi_stems.trennen", str(ordner), self._datei],
                stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                cwd=paket, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                start_new_session=os.name == "posix")
            self._laufend = kennung
            prozess = self._prozess
        ergebnis = fehler = None
        for zeile in prozess.stdout:
            try:
                meldung = json.loads(zeile)
            except ValueError:
                continue
            ergebnis, fehler = meldung.pop("ergebnis", ergebnis), meldung.pop("fehler", fehler)
            if meldung:
                try:
                    self._lager.aendern(kennung, sichern=False, **meldung)  # Karte schonen
                except Unbekannt:
                    pass
        code = prozess.wait()
        prozess.stdout.close()
        with self._schloss:
            self._laufend = self._prozess = None
        if self._ende:
            return  # bleibt "läuft" und startet beim nächsten Mal neu
        if not ergebnis and not fehler:
            fehler = f"Trennung wurde abgebrochen (Code {code})"
        self._abschliessen(kennung, ergebnis, fehler)

    def _uebernehmen(self, kennung, spuren):
        """Spuren mit Ton in die Bibliothek legen; geht das nicht, bleibt der Auftrag trotzdem brauchbar."""
        a, fertig = self._lager.holen(kennung), []
        for s in spuren:
            bib = None
            if not s["empty"]:
                try:
                    wav = self._lager.ordner(kennung) / f"{s['name']}.app.wav"
                    bib = self._bibliothek.spur_uebernehmen(songname(a["name"]), s["name"], wav)["id"]
                except Unbekannt:
                    raise
                except Exception as e:
                    log.warning("Auftrag %s, Spur %s nicht in der Bibliothek: %s", kennung, s["name"], e)
            fertig.append({**s, "bib": bib})
        return fertig

    def _abschliessen(self, kennung, ergebnis, fehler):
        felder = dict(restzeit=None, hinweis=None, beendet=time.time())
        try:
            if ergebnis:
                self._lager.aendern(kennung, status="fertig", fortschritt=100, dauer=ergebnis["dauer"],
                                    spuren=self._uebernehmen(kennung, ergebnis["spuren"]), gain=ergebnis["gain"], **felder)
            else:
                self._lager.aendern(kennung, status="fehler", fehler=fehler, **felder)
            log.info("Auftrag %s: %s", kennung, "fertig" if ergebnis else fehler)
        except Unbekannt:
            pass  # inzwischen gelöscht

    def _stoppen(self):
        """Nur mit gehaltenem Schloss aufrufen."""
        p = self._prozess
        if p and p.poll() is None:
            if os.name == "posix":
                os.killpg(p.pid, signal.SIGKILL)  # samt ffmpeg
            else:
                p.kill()
            p.wait()

    def loeschen(self, kennung):
        with self._schloss:
            self._lager.ordner(kennung)
            if self._laufend == kennung:
                self._stoppen()
            self._lager.loeschen(kennung)

    def beenden(self):
        with self._schloss:
            self._ende = True
            self._stoppen()
        self._wecker.set()
        self.join(10)
