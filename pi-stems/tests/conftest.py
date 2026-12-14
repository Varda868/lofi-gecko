"""Gemeinsame Testhilfen: winziges ONNX-Modell mit den Ein- und Ausgängen von HTDemucs 6s."""
import os
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SR, N = 44100, 343980
# Anteil jeder Spur am Gemisch, Reihenfolge wie im echten Modell
ANTEILE = {"drums": 0.4, "bass": 0.3, "other": 0.2, "vocals": 0.1, "guitar": 0.0, "piano": 0.0}


@pytest.fixture(scope="session")
def ffmpeg():
    pfad = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not pfad:
        import imageio_ffmpeg
        pfad = imageio_ffmpeg.get_ffmpeg_exe()
    return pfad


@pytest.fixture(scope="session")
def modell(tmp_path_factory):
    """Teilt das Gemisch nach festen Anteilen auf sechs Spuren auf."""
    import onnx
    from onnx import TensorProto, helper
    gew = helper.make_tensor("g", TensorProto.FLOAT, [1, 6, 1, 1], list(ANTEILE.values()))
    achse = helper.make_tensor("achse", TensorProto.INT64, [1], [1])
    graph = helper.make_graph(
        [helper.make_node("Unsqueeze", ["mix", "achse"], ["m"]), helper.make_node("Mul", ["m", "g"], ["stems"])],
        "mini",
        [helper.make_tensor_value_info("mix", TensorProto.FLOAT, [1, 2, N])],
        [helper.make_tensor_value_info("stems", TensorProto.FLOAT, [1, 6, 2, N])], [gew, achse])
    m = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    m.ir_version = 9
    pfad = tmp_path_factory.mktemp("modell") / "mini.onnx"
    onnx.save(m, pfad)
    return pfad


def wav_schreiben(pfad, daten, rate=SR):
    import wave
    d = np.clip(np.asarray(daten) * 32767, -32768, 32767).astype("<i2")
    with wave.open(str(pfad), "wb") as w:
        w.setnchannels(d.shape[0])
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(d.T.tobytes())


def wav_lesen(pfad):
    import wave
    with wave.open(str(pfad)) as w:
        kan, rate = w.getnchannels(), w.getframerate()
        d = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, kan).T / 32767
    return d, rate


@pytest.fixture
def song(tmp_path):
    """20 s Stereo, zwei Töne, links lauter als rechts."""
    t = np.arange(20 * SR) / SR
    mono = 0.4 * np.sin(2 * np.pi * 220 * t) + 0.2 * np.sin(2 * np.pi * 3000 * t)
    pfad = tmp_path / "song.wav"
    wav_schreiben(pfad, np.stack([mono, 0.5 * mono]))
    return pfad
