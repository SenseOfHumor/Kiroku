"""Portable original-audio evidence, including compatibility with saved AAC jobs."""

import threading
from pathlib import Path

from kiroku.visual.media import run


def portable_audio(directory: Path, asset: dict) -> dict:
    source = directory / asset["path"]
    if not source.resolve().is_relative_to(directory.resolve()) or not source.is_file():
        raise ValueError(
            "The retained audio asset is missing. Process the source again with audio retention enabled."
        )
    if asset["mime_type"] == "audio/wav":
        return dict(asset)
    # Cached once per saved result, without inference or changing its original asset.
    target = directory / "audio/playback.wav"
    target.parent.mkdir(exist_ok=True)
    if not target.exists():
        temp = target.with_name("playback.tmp.wav")
        try:
            run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-threads",
                    "2",
                    "-y",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-i",
                    str(source),
                    "-vn",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    str(temp),
                ],
                threading.Event(),
            )
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    return {
        **asset,
        "path": "audio/playback.wav",
        "mime_type": "audio/wav",
        "size_bytes": target.stat().st_size,
    }
