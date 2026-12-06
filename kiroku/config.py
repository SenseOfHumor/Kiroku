import os
import platform
from pathlib import Path

APPLE = platform.system() == "Darwin" and platform.machine() == "arm64"
MODEL_REPO = (
    "mlx-community/whisper-large-v3-mlx" if APPLE else "Systran/faster-whisper-large-v3"
)
MODEL_REVISION = "49e6aa286ad60c14352c404340ded53710378a11" if APPLE else "main"
DATA = Path(
    os.environ.get("KIROKU_DATA_DIR", Path.home() / ".local/share/kiroku")
).expanduser()
MODEL_PATH = os.environ.get("KIROKU_MODEL_PATH")
MAX_UPLOAD = int(os.environ.get("KIROKU_MAX_UPLOAD_MB", "2048")) * 1024 * 1024
