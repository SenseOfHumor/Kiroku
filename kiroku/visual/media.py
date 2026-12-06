"""Bounded local decoding with original presentation timestamps."""

import json
import subprocess
import threading
from pathlib import Path

from pydantic import BaseModel, Field


class Settings(BaseModel):
    preset: str = Field(
        default="presentation", pattern="^(presentation|screen|motion)$"
    )
    fps: float = Field(default=2, ge=0.5, le=5)
    threshold: float = Field(default=0.18, ge=0.03, le=0.8)
    minimum: float = Field(default=0.5, ge=0.2, le=10)
    stability: float = Field(default=0.5, ge=0.2, le=3)
    periodic: float = Field(default=60, ge=0, le=300)
    quality: int = Field(default=92, ge=60, le=100)
    audio_track: int = Field(default=0, ge=0, le=31)
    include_audio: bool = False
    sequential: bool = False


class Cancelled(Exception):
    pass


def run(args, cancel: threading.Event, timeout=7200):
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        import time

        deadline = time.monotonic() + timeout
        while True:
            try:
                out, err = proc.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                if cancel.is_set() or time.monotonic() > deadline:
                    proc.kill()
                    proc.communicate()
                    if cancel.is_set():
                        raise Cancelled() from None
                    raise ValueError(
                        "Decoder timed out. Try a shorter recording."
                    ) from None
        if proc.returncode:
            raise ValueError(
                "Media decoding failed. Convert the recording to MP4 and retry."
            )
        return out


def probe(path: Path, cancel: threading.Event):
    raw = json.loads(
        run(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-show_entries",
                "format=duration,start_time:stream=index,codec_type,width,height,start_time,duration,time_base:stream_tags=language,DURATION:stream_disposition=attached_pic",
                "-of",
                "json",
                str(path),
            ],
            cancel,
            30,
        )
    )
    streams = raw.get("streams", [])
    videos = [
        s
        for s in streams
        if s.get("codec_type") == "video"
        and not s.get("disposition", {}).get("attached_pic")
    ]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    if not videos:
        raise ValueError(
            "No video stream found. Use Audio Transcription for audio-only files."
        )
    if len(streams) > 32:
        raise ValueError("This recording has too many streams (maximum 32).")
    v = videos[0]
    if int(v.get("width", 0)) * int(v.get("height", 0)) > 3840 * 2160:
        raise ValueError(
            "Video exceeds the 4K decoding limit. Resize it before importing."
        )
    origin = float(raw.get("format", {}).get("start_time", 0) or 0)
    duration = raw.get("format", {}).get("duration")
    duration_us = round(float(duration) * 1e6) if duration else None

    def stream_end(stream):
        offset = float(stream.get("start_time", origin)) - origin
        if stream.get("duration"):
            return round((offset + float(stream["duration"])) * 1e6), "stream duration"
        tag = stream.get("tags", {}).get("DURATION")
        if tag:
            try:
                hours, minutes, seconds = map(float, tag.split(":"))
                return round(
                    (hours * 3600 + minutes * 60 + seconds - origin) * 1e6
                ), "container stream end tag"
            except (ValueError, TypeError):
                pass
        return None, "container duration estimate"

    video_end, video_end_provenance = stream_end(v)
    ends = [stream_end(s)[0] for s in [v, *audios]]
    if all(end is not None for end in ends):
        duration_us = max(ends)
    if duration_us and duration_us > 4 * 3600 * 1e6:
        raise ValueError("Visual jobs are limited to four hours.")
    return {
        "duration_us": duration_us,
        "timeline_origin_us": round(origin * 1e6),
        "video_stream_index": v["index"],
        "video_start_offset_us": round(
            (float(v.get("start_time", origin)) - origin) * 1e6
        ),
        "video_end_us": video_end if video_end is not None else duration_us,
        "video_end_provenance": video_end_provenance,
        "video_time_base": v.get("time_base"),
        "width": v["width"],
        "height": v["height"],
        "audio_tracks": [
            {
                "index": a["index"],
                "offset_us": round((float(a.get("start_time", origin)) - origin) * 1e6),
                "language": a.get("tags", {}).get("language", "unknown"),
            }
            for a in audios
        ],
        "warnings": (
            ["Video stream end is unavailable; using the container end as an estimate."]
            if duration_us and video_end is None
            else []
        )
        + (
            []
            if duration_us
            else [
                "Container duration unavailable; progress is indeterminate. The final interval has an unknown end; speech beyond the last sampled frame is kept unmatched."
            ]
        ),
    }
