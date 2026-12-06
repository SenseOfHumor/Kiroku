"""Platform adapter. No HTTP, storage, or UI dependencies."""

import wave
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from huggingface_hub import snapshot_download

from kiroku.config import APPLE, MODEL_PATH, MODEL_REPO, MODEL_REVISION

Progress = Callable[[dict, float, float], None]


class Transcriber(Protocol):
    def transcribe(
        self, audio: Path, language: str, hint: str, on_progress: Progress | None = None
    ) -> dict: ...


def model_location() -> str | None:
    if MODEL_PATH:
        path = Path(MODEL_PATH).expanduser()
        required = (
            ("config.json", "weights.npz")
            if APPLE
            else ("config.json", "model.bin", "tokenizer.json")
        )
        return str(path) if all((path / f).is_file() for f in required) else None
    try:
        patterns = (
            ["config.json", "weights.npz"]
            if APPLE
            else [
                "config.json",
                "model.bin",
                "tokenizer.json",
                "vocabulary.*",
                "preprocessor_config.json",
            ]
        )
        path = snapshot_download(
            MODEL_REPO,
            revision=MODEL_REVISION,
            local_files_only=True,
            allow_patterns=patterns,
        )
        required = (
            ("config.json", "weights.npz")
            if APPLE
            else ("config.json", "model.bin", "tokenizer.json")
        )
        return path if all((Path(path) / f).is_file() for f in required) else None
    except (OSError, ValueError):
        return None


def download_model() -> str:
    if MODEL_PATH and not model_location():
        raise ValueError(
            "KIROKU_MODEL_PATH is incomplete. Remove the override to download the default model."
        )
    patterns = (
        ["config.json", "weights.npz"]
        if APPLE
        else [
            "config.json",
            "model.bin",
            "tokenizer.json",
            "vocabulary.*",
            "preprocessor_config.json",
        ]
    )
    return snapshot_download(
        MODEL_REPO, revision=MODEL_REVISION, allow_patterns=patterns
    )


class WhisperEngine:
    def transcribe(
        self, audio: Path, language: str, hint: str, on_progress: Progress | None = None
    ) -> dict:
        location = model_location()
        if not location:
            raise RuntimeError(
                "Download the Whisper model in Settings before transcribing."
            )
        with wave.open(str(audio), "rb") as wav:
            duration = wav.getnframes() / wav.getframerate()
        if APPLE:
            return self._mlx(audio, location, language, hint, duration, on_progress)
        from faster_whisper import WhisperModel

        if not hasattr(self, "_model"):
            self._model = WhisperModel(
                location, device="cpu", compute_type="int8", local_files_only=True
            )
        segments, info = self._model.transcribe(
            str(audio),
            language=None if language == "auto" else language,
            initial_prompt=hint or None,
            beam_size=5,
            vad_filter=True,
            word_timestamps=True,
            condition_on_previous_text=False,
        )
        result = {"language": info.language, "segments": []}
        if on_progress:
            on_progress(result, 0, duration)
        for segment in segments:
            result["segments"].append(
                {
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text,
                    "words": [
                        {
                            "start": w.start,
                            "end": w.end,
                            "word": w.word,
                            "probability": w.probability,
                        }
                        for w in (segment.words or [])
                    ],
                }
            )
            if on_progress:
                on_progress(result, min(segment.end, duration), duration)
        if on_progress:
            on_progress(result, duration, duration)
        return result

    def _mlx(self, audio, location, language, hint, duration, on_progress):
        """Bounded windows with overlapping context and word-based ownership.

        Each 30-second core gets two seconds of context on either side.
        Word midpoints assign overlap to exactly one core; timestamps remain
        relative to the original recording. No global patches to MLX internals.
        """
        import mlx_whisper
        import numpy as np

        result = {"language": language if language != "auto" else None, "segments": []}
        if on_progress:
            on_progress(result, 0, duration)
        with wave.open(str(audio), "rb") as wav:
            rate = wav.getframerate()
            if rate != 16000 or wav.getnchannels() != 1 or wav.getsampwidth() != 2:
                raise ValueError(
                    "The inference adapter requires mono 16 kHz PCM16 WAV."
                )
            for frame in range(0, wav.getnframes(), 30 * rate):
                start = frame / rate
                end = min(start + 30, duration)
                context_start = max(0, start - 2)
                context_end = min(duration, end + 2)
                wav.setpos(round(context_start * rate))
                samples = (
                    np.frombuffer(
                        wav.readframes(round((context_end - context_start) * rate)),
                        dtype="<i2",
                    ).astype(np.float32)
                    / 32768.0
                )
                window = mlx_whisper.transcribe(
                    samples,
                    path_or_hf_repo=location,
                    language=result["language"],
                    task="transcribe",
                    initial_prompt=hint or None,
                    condition_on_previous_text=False,
                    temperature=(0.0, 0.2, 0.4),
                    word_timestamps=True,
                    verbose=None,
                )
                result["language"] = window.get("language") or result["language"]
                result["segments"].extend(
                    owned_segments(
                        window.get("segments", []), context_start, start, end
                    )
                )
                if on_progress:
                    on_progress(result, end, duration)
        return result


def owned_segments(
    segments: list[dict], offset: float, start: float, end: float
) -> list[dict]:
    """Keep words belonging to a core window; retain absolute timestamps."""
    owned = []
    for segment in segments:
        words = segment.get("words", [])
        if words:
            keep = [
                word
                for word in words
                if start <= offset + (word["start"] + word["end"]) / 2 < end
            ]
            if keep:
                owned.append(
                    {
                        "start": max(start, offset + keep[0]["start"]),
                        "end": min(end, offset + keep[-1]["end"]),
                        "text": "".join(word["word"] for word in keep),
                        "words": [
                            {
                                **word,
                                "start": offset + word["start"],
                                "end": offset + word["end"],
                            }
                            for word in keep
                        ],
                    }
                )
        elif start <= offset + (segment["start"] + segment["end"]) / 2 < end:
            owned.append(
                {
                    "start": max(start, offset + segment["start"]),
                    "end": min(end, offset + segment["end"]),
                    "text": segment["text"],
                }
            )
    return owned
