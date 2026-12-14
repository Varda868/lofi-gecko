"""Passwort nur als Hash (scrypt) aufbewahren und prüfen, mit Bremse gegen Durchprobieren."""
import base64
import hashlib
import hmac
import os
import threading
import time

_N, _R, _P = 2 ** 14, 8, 1


def _scrypt(passwort, salz, n=_N, r=_R, p=_P):
    return hashlib.scrypt(passwort.encode("utf-8"), salt=salz, n=n, r=r, p=p, dklen=32)


def hash_bilden(passwort):
    salz = os.urandom(16)
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return f"scrypt${_N}${_R}${_P}${b64(salz)}${b64(_scrypt(passwort, salz))}"


class Pruefer:
    """scrypt ist absichtlich langsam; nach dem ersten Treffer reicht ein schneller Vergleich im RAM."""

    def __init__(self, gespeichert, versuche=10, sperre_s=60, uhr=time.monotonic):
        self._gespeichert, self._versuche, self._sperre_s, self._uhr = gespeichert, versuche, sperre_s, uhr
        self._ram_schluessel = os.urandom(32)
        self._bekannt = None
        self._fehler = 0
        self._gesperrt_bis = 0.0
        self._schloss = threading.Lock()

    def _kurz(self, passwort):
        return hmac.new(self._ram_schluessel, passwort.encode("utf-8"), "sha256").digest()

    def gesperrt(self):
        return self._uhr() < self._gesperrt_bis

    def stimmt(self, passwort):
        kurz = self._kurz(passwort)
        if self._bekannt and hmac.compare_digest(kurz, self._bekannt):
            return True
        with self._schloss:
            if not self._gespeichert or self.gesperrt():
                return False
            _, n, r, p, salz, soll = self._gespeichert.split("$")
            ist = _scrypt(passwort, base64.b64decode(salz), int(n), int(r), int(p))
            if hmac.compare_digest(ist, base64.b64decode(soll)):
                self._bekannt, self._fehler = kurz, 0
                return True
            self._fehler += 1
            if self._fehler >= self._versuche:
                self._fehler, self._gesperrt_bis = 0, self._uhr() + self._sperre_s
            return False
