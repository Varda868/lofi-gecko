"""Einstellungen aus einer JSON-Datei. Das Passwort steht dort nur als Hash."""
import json
import os
from dataclasses import dataclass, field, fields
from pathlib import Path

from .passwort import hash_bilden


@dataclass
class Einstellungen:
    adresse: str = "127.0.0.1"   # nur diese eine Adresse, nie 0.0.0.0
    port: int = 8600
    daten: str = "/var/lib/lofi-stems"
    modell: str = "/opt/lofi-stems/modelle/htdemucs_6s_fp16weights.onnx"
    ffmpeg: str = "ffmpeg"
    key_hash: str = ""           # setzen mit: python -m lofi_stems passwort
    herkunft: list = field(default_factory=lambda: ["https://varda868.github.io"])
    threads: int = 3
    max_ram_mb: int = 2500       # harte Grenze für den Rechenprozess
    max_temp: float = 80         # darüber Pause zwischen den Abschnitten, 0 = aus
    max_mb: float = 150          # je Upload
    max_minuten: float = 15      # je Trennung (ganzer Song oder Stück)
    max_song_minuten: float = 180  # je Song in der Song-Ablage (Schneiden)
    songs_gb: float = 5          # alle Songs der Song-Ablage zusammen
    speicher_gb: float = 10      # alle Aufträge zusammen
    bibliothek_gb: float = 10    # gemeinsame Bibliothek, kommt dazu
    reserve_gb: float = 5        # so viel bleibt auf der Karte immer frei
    aufraeumen_tage: float = 0   # 0 = nie automatisch löschen


def _lesen(pfad):
    return json.loads(Path(pfad).read_text(encoding="utf-8"))


def laden(pfad):
    roh = _lesen(pfad)
    unbekannt = set(roh) - {f.name for f in fields(Einstellungen)}
    if unbekannt:
        raise ValueError("unbekannte Einstellung: " + ", ".join(sorted(unbekannt)))
    e = Einstellungen(**roh)
    if e.adresse in ("", "0.0.0.0", "::"):
        raise ValueError("adresse: bitte genau eine Adresse im Heimnetz eintragen")
    return e


def passwort_eintragen(pfad, passwort):
    roh = _lesen(pfad)
    roh["key_hash"] = hash_bilden(passwort)
    neu = Path(str(pfad) + ".neu")
    with open(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(json.dumps(roh, ensure_ascii=False, indent=2) + "\n")
    if os.name == "posix":  # Rechte und Gruppe der alten Datei übernehmen
        alt = os.stat(pfad)
        os.chown(neu, alt.st_uid, alt.st_gid)
        os.chmod(neu, alt.st_mode & 0o777)
    os.replace(neu, pfad)
