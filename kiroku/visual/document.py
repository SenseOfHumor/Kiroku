"""Canonical manifest and deterministic temporal ownership; no generated text."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator
from typing_extensions import NotRequired, TypedDict


class Speech(TypedDict):
    id: str
    start_us: int
    end_us: int
    text: str
    asr_segment_id: NotRequired[str]


class Asset(TypedDict):
    id: str
    path: str
    mime_type: str
    size_bytes: int
    width: NotRequired[int]
    height: NotRequired[int]
    start_us: NotRequired[int]


class VisualInterval(TypedDict):
    id: str
    start_us: int
    end_us: int | None
    coverage_end_us: NotRequired[int]
    representative_frame_us: int
    image_asset_id: str
    reason: str
    difference_score: NotRequired[float | None]
    word_ids: list[str]
    asr_segment_ids: list[str]
    text: str


def interval_end(interval):
    return (
        interval["end_us"]
        if interval["end_us"] is not None
        else interval["coverage_end_us"]
    )


class Source(TypedDict, total=False):
    filename: str
    duration_us: int | None
    timeline_origin_us: int
    video_stream_index: int
    audio_stream_index: int | None
    video_start_offset_us: int
    audio_start_offset_us: int | None
    video_end_us: int | None
    video_time_base: str | None
    video_end_provenance: str
    width: int
    height: int
    audio_tracks: list[dict]
    warnings: list[str]


class Processing(TypedDict, total=False):
    audio_included: bool
    visual_algorithm: str
    settings: dict
    alignment_granularity: Literal["word", "segment", "mixed"]
    asr_status: Literal["absent", "complete", "failed"]
    status: Literal["complete", "partial"]
    warnings: list[str]
    timestamp_units: Literal["microseconds"]
    timing_provenance: str
    boundary_policy: str
    asr_model: str
    diagnostics: dict


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0"] = "1.0"
    job_id: str
    source: Source
    processing: Processing
    visual_segments: list[VisualInterval]
    words: list[Speech]
    asr_segments: list[Speech]
    unmatched_speech: list[Speech]
    assets: list[Asset]
    raw_asr: dict

    @model_validator(mode="after")
    def integrity(self):
        assets = {a["id"] for a in self.assets}
        if len(assets) != len(self.assets):
            raise ValueError("Duplicate assets")
        assigned = []
        last = None
        for segment in self.visual_segments:
            if (
                segment["image_asset_id"] not in assets
                or interval_end(segment) <= segment["start_us"]
            ):
                raise ValueError("Invalid visual evidence")
            if last is not None and segment["start_us"] < last:
                raise ValueError("Overlapping visual intervals")
            last = interval_end(segment)
            assigned.extend(segment["word_ids"])
        assigned.extend(
            w["id"] for w in self.unmatched_speech if w["id"].startswith("w")
        )
        if sorted(assigned) != sorted(w["id"] for w in self.words):
            raise ValueError("Speech must have exactly one owner")
        from pathlib import PurePosixPath

        ids = [s["id"] for s in self.visual_segments]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate visual interval IDs")
        word_ids = {w["id"] for w in self.words}
        segment_ids = {s["id"] for s in self.asr_segments}
        if len(word_ids) != len(self.words) or len(segment_ids) != len(
            self.asr_segments
        ):
            raise ValueError("Duplicate speech IDs")
        for asset in self.assets:
            path = PurePosixPath(asset["path"])
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in asset["path"]
                or asset["size_bytes"] < 0
            ):
                raise ValueError("Invalid asset path or size")
        for word in self.words:
            if (
                word.get("asr_segment_id") not in segment_ids
                or word["end_us"] < word["start_us"]
            ):
                raise ValueError("Invalid source word")
        for v in self.visual_segments:
            if not set(v["asr_segment_ids"]).issubset(segment_ids):
                raise ValueError("Unknown ASR segment reference")
        coarse_ids = segment_ids - {w["asr_segment_id"] for w in self.words}
        coarse_assigned = [
            s
            for v in self.visual_segments
            for s in v["asr_segment_ids"]
            if s in coarse_ids
        ]
        coarse_assigned += [
            s["id"] for s in self.unmatched_speech if s["id"] in coarse_ids
        ]
        if sorted(coarse_assigned) != sorted(coarse_ids):
            raise ValueError("Coarse speech must have exactly one owner")
        return self


def align(job_id, source, settings, visuals, assets, raw, warnings, audio_status):
    words, segments, unmatched = [], [], []
    for i, segment in enumerate(raw.get("segments", [])):
        offset = source.get("audio_start_offset_us") or 0
        record = {
            "id": f"a{i:05d}",
            "start_us": round(segment["start"] * 1e6) + offset,
            "end_us": round(segment["end"] * 1e6) + offset,
            "text": segment["text"],
        }
        segments.append(record)
        for word in segment.get("words", []):
            words.append(
                {
                    "id": f"w{len(words):06d}",
                    "start_us": round(word["start"] * 1e6) + offset,
                    "end_us": round(word["end"] * 1e6) + offset,
                    "text": word["word"],
                    "asr_segment_id": record["id"],
                }
            )
    # Mixed backend output is handled per original segment, never dropping coarse text.
    word_segment_ids = {w["asr_segment_id"] for w in words}
    index = 0
    for word in sorted(words, key=lambda w: (w["start_us"] + w["end_us"]) / 2):
        mid = (word["start_us"] + word["end_us"]) / 2
        while index < len(visuals) and mid >= interval_end(visuals[index]):
            index += 1
        if index < len(visuals) and visuals[index]["start_us"] <= mid < interval_end(
            visuals[index]
        ):
            owner = visuals[index]
            owner["word_ids"].append(word["id"])
            if word["asr_segment_id"] not in owner["asr_segment_ids"]:
                owner["asr_segment_ids"].append(word["asr_segment_id"])
        else:
            unmatched.append(word)
    for segment in segments:
        if segment["id"] in word_segment_ids:
            continue
        overlaps = [
            max(
                0,
                min(interval_end(v), segment["end_us"])
                - max(v["start_us"], segment["start_us"]),
            )
            for v in visuals
        ]
        if overlaps and max(overlaps) > 0:
            visuals[overlaps.index(max(overlaps))]["asr_segment_ids"].append(
                segment["id"]
            )
        else:
            unmatched.append(segment)
    by_word = {w["id"]: w for w in words}
    by_segment = {s["id"]: s for s in segments}
    for v in visuals:
        pieces = [by_word[w] for w in v["word_ids"]] + [
            by_segment[s] for s in v["asr_segment_ids"] if s not in word_segment_ids
        ]
        v["text"] = "".join(
            p["text"] for p in sorted(pieces, key=lambda p: p["start_us"])
        ).strip()
    return Manifest(
        job_id=job_id,
        source=source,
        processing={
            "visual_algorithm": "ssim-reference-v1",
            "settings": settings.model_dump(),
            "alignment_granularity": "word"
            if words and len(word_segment_ids) == len(segments)
            else "segment"
            if not words
            else "mixed",
            "asr_status": audio_status,
            "status": "partial" if audio_status == "failed" else "complete",
            "warnings": warnings,
            "timestamp_units": "microseconds",
            "timing_provenance": "FFmpeg source PTS minus container origin; ASR timestamps are estimates",
            "boundary_policy": "[start,end); midpoint ties go forward; final endpoint unmatched",
        },
        visual_segments=visuals,
        words=words,
        asr_segments=segments,
        unmatched_speech=unmatched,
        assets=assets,
        raw_asr=raw,
    )
