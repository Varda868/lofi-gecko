"""Kleine Auskünfte über den Pi."""
from pathlib import Path


def temperatur():
    """CPU-Temperatur in °C, None wenn das Gerät keine meldet."""
    try:
        return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except (OSError, ValueError):
        return None
