import os
import subprocess
import sys
from pathlib import Path

PAKET = Path(__file__).resolve().parents[1]


def test_onnx_runtime_meldet_nichts_an_microsoft(tmp_path, modell):
    """Seit 1.29 schickt ONNX Runtime von sich aus Nutzungsdaten. Die Gerätekennung auf der Platte verrät es."""
    umgebung = {k: v for k, v in os.environ.items() if k not in ("ORT_DISABLE_TELEMETRY", "CI", "XDG_CACHE_HOME")}
    umgebung.update(HOME=str(tmp_path), USERPROFILE=str(tmp_path), LOCALAPPDATA=str(tmp_path))
    lauf = subprocess.run(
        [sys.executable, "-c", "import sys; from lofi_stems.einstellungen import Einstellungen;"
         "from lofi_stems.trennen import _sitzung; _sitzung(Einstellungen(modell=sys.argv[1]));"
         "import os; print(os.environ.get('ORT_DISABLE_TELEMETRY'))", str(modell)],
        cwd=PAKET, env=umgebung, capture_output=True, text=True)
    assert lauf.returncode == 0, lauf.stderr
    assert [str(f) for f in tmp_path.rglob("*") if f.name in ("deviceid", "onnxruntime.db")] == []
    assert lauf.stdout.strip() == "1"
