"""Lofi Gecko – Spurtrennung als Dienst im Heimnetz (HTDemucs 6s, ONNX)."""
import os

# ONNX Runtime schickt seit 1.29 von sich aus Nutzungsdaten an Microsoft. Das lässt sich nur
# abschalten, bevor es geladen wird; der Aufruf disable_telemetry_events() reicht nicht.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

VERSION = "1.1.0"
SPUREN = ("drums", "bass", "other", "vocals", "guitar", "piano")  # Reihenfolge des Modells
