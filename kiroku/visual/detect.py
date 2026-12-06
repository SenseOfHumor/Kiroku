"""SSIM detector. Onset owns the boundary; settled image owns the evidence."""

import subprocess
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter

from kiroku.config import MAX_VISUAL_ASSETS
from kiroku.visual.media import Cancelled


def distance(a, b):
    a, b = a.astype(np.float32), b.astype(np.float32)
    ma, mb = uniform_filter(a, 7), uniform_filter(b, 7)
    va, vb = uniform_filter(a * a, 7) - ma * ma, uniform_filter(b * b, 7) - mb * mb
    cov = uniform_filter(a * b, 7) - ma * mb
    score = ((2 * ma * mb + 6.5025) * (2 * cov + 58.5225)) / (
        (ma * ma + mb * mb + 6.5025) * (va + vb + 58.5225)
    )
    return float(np.clip(1 - score.mean(), 0, 1))


def evidence(reference, current, threshold):
    score = distance(reference, current)
    regions = [
        distance(a, b)
        for ar, br in zip(
            np.array_split(reference, 4), np.array_split(current, 4), strict=True
        )
        for a, b in zip(
            np.array_split(ar, 4, axis=1), np.array_split(br, 4, axis=1), strict=True
        )
    ]
    changed = sum(s > threshold for s in regions) / 16
    return score, changed


class Detector:
    def __init__(self, settings, save):
        self.s, self.save = settings, save
        self.segments = []
        self.reference = self.previous = None
        self.candidate = None
        self.last_time = 0
        self.samples = 0
        self.pending_image = None

    def accept(self, onset, stamp, image, reason, score=None):
        if len(self.segments) >= 2000:
            raise ValueError(
                "2,000-frame limit reached. Increase the threshold or periodic interval."
            )
        if self.segments:
            self.segments[-1]["end_us"] = onset
        asset = self.save(image, len(self.segments))
        self.segments.append(
            {
                "id": f"v{len(self.segments):04d}",
                "start_us": onset,
                "end_us": None,
                "representative_frame_us": stamp,
                "image_asset_id": asset,
                "reason": reason,
                "difference_score": score,
                "word_ids": [],
                "asr_segment_ids": [],
                "text": "",
            }
        )
        self.reference = np.asarray(image.convert("L").resize(self.shape))
        self.reference_color = np.asarray(image.resize(self.shape)).astype(np.float32)
        self.candidate = None

    def feed(self, stamp, image):
        if self.reference is None:
            scale = 640 / max(image.size)
            self.shape = (
                max(8, round(image.width * scale)),
                max(8, round(image.height * scale)),
            )
            self.accept(stamp, stamp, image, "initial")
        current = np.asarray(image.convert("L").resize(self.shape))
        score, regional = evidence(self.reference, current, self.s.threshold)
        adjacent = distance(self.previous, current) if self.previous is not None else 0
        color_distance = float(
            np.abs(
                np.asarray(image.resize(self.shape)).astype(np.float32)
                - self.reference_color
            ).mean()
            / 255
        )
        meaningful = (
            score >= self.s.threshold
            or regional >= 1 / 16
            or color_distance >= self.s.threshold
        )
        age = (stamp - self.segments[-1]["start_us"]) / 1e6
        if meaningful and age >= self.s.minimum:
            if self.candidate is None:
                self.candidate = [
                    stamp,
                    stamp,
                    "abrupt"
                    if adjacent >= self.s.threshold
                    else "regional"
                    if score < self.s.threshold
                    else "accumulated",
                ]
            if adjacent > self.s.threshold / 3:
                self.candidate[1] = stamp
            settled = (stamp - self.candidate[1]) / 1e6 >= self.s.stability
            timeout = (stamp - self.candidate[0]) / 1e6 >= max(3, self.s.stability * 4)
            if settled or timeout:
                self.accept(
                    self.candidate[0],
                    stamp,
                    image,
                    self.candidate[2] if settled else "motion fallback",
                    score,
                )
        elif not meaningful:
            self.candidate = None
        if self.s.periodic and age >= self.s.periodic and self.candidate is None:
            self.accept(stamp, stamp, image, "periodic", score)
        self.pending_image = image.copy() if self.candidate else None
        self.previous, self.last_time = current, stamp
        self.samples += 1

    def finish(self, end):
        if self.candidate and self.pending_image is not None:
            self.accept(
                self.candidate[0], self.last_time, self.pending_image, "motion fallback"
            )
        if self.segments:
            self.segments[-1]["end_us"] = (
                max(self.last_time + 1, end) if end is not None else None
            )
            self.segments[-1]["coverage_end_us"] = self.last_time + 1
        return self.segments


def analyze(source, meta, settings, directory: Path, cancel, progress):
    assets = []

    def save(image, index):
        name = f"frames/frame{index:04d}.webp"
        target = directory / name
        target.parent.mkdir(exist_ok=True)
        image.save(target, quality=settings.quality, method=4)
        if (
            sum(a["size_bytes"] for a in assets) + target.stat().st_size
            > MAX_VISUAL_ASSETS
        ):
            raise ValueError(
                "Frame assets exceed the configured budget. Use fewer snapshots."
            )
        assets.append(
            {
                "id": f"frame{index:04d}",
                "path": name,
                "mime_type": "image/webp",
                "width": image.width,
                "height": image.height,
                "size_bytes": target.stat().st_size,
            }
        )
        return assets[-1]["id"]

    detector = Detector(settings, save)
    # select preserves source PTS; showinfo records exactly the frames sent to PNG.
    with tempfile.NamedTemporaryFile() as diagnostics:
        args = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "info",
            "-threads",
            "2",
            "-filter_threads",
            "1",
            "-protocol_whitelist",
            "file,pipe",
            "-copyts",
            "-i",
            str(source),
            "-map",
            f"0:{meta['video_stream_index']}",
            "-vf",
            f"select=isnan(prev_selected_t)+gte(t-prev_selected_t\\,{1 / settings.fps}),showinfo",
            "-fps_mode",
            "passthrough",
            "-threads",
            "1",
            "-f",
            "image2pipe",
            "-c:v",
            "png",
            "pipe:1",
        ]
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=diagnostics) as proc:
            import io
            import re
            import struct

            finished = threading.Event()

            def watchdog():
                deadline = time.monotonic() + 7200
                while not finished.wait(0.1):
                    if cancel.is_set() or time.monotonic() > deadline:
                        if proc.poll() is None:
                            proc.kill()
                        return

            guard = threading.Thread(target=watchdog, daemon=True)
            guard.start()
            log_offset, log_tail = 0, b""
            pending_pts = deque()
            try:
                start = time.monotonic()
                while True:
                    if cancel.is_set():
                        raise Cancelled()
                    if time.monotonic() - start > 7200:
                        raise ValueError("Visual analysis timed out.")
                    signature = proc.stdout.read(8)
                    if not signature:
                        break
                    if signature != b"\x89PNG\r\n\x1a\n":
                        raise ValueError("Invalid decoded frame.")
                    data = bytearray(signature)
                    while True:
                        header = proc.stdout.read(8)
                        if len(header) != 8:
                            raise ValueError("Truncated decoded frame.")
                        length = struct.unpack(">I", header[:4])[0]
                        if (
                            length > 64 * 1024 * 1024
                            or len(data) + length > 64 * 1024 * 1024
                        ):
                            raise ValueError("Decoded frame exceeds memory limit.")
                        data.extend(header)
                        data.extend(proc.stdout.read(length + 4))
                        if header[4:] == b"IEND":
                            break
                    # Independent file offset: do not seek the descriptor FFmpeg writes.
                    with open(diagnostics.name, "rb") as log:
                        log.seek(log_offset)
                        chunk = log.read(1024 * 1024)
                        log_offset += len(chunk)
                    lines = (log_tail + chunk).split(b"\n")
                    log_tail = lines.pop()
                    for line in lines:
                        match = re.search(rb"pts_time:([\-0-9.e+]+)", line)
                        if match:
                            pending_pts.append(float(match[1]))
                    if not pending_pts:
                        raise ValueError(
                            "Decoder did not expose frame presentation timestamps."
                        )
                    stamp = (
                        round(pending_pts.popleft() * 1e6) - meta["timeline_origin_us"]
                    )
                    with Image.open(io.BytesIO(data)) as image:
                        detector.feed(stamp, image.convert("RGB"))
                    if stamp > 4 * 3600 * 1e6:
                        raise ValueError("Decoded timeline exceeds four hours.")
                    progress(stamp, len(detector.segments))
                if proc.wait(timeout=10):
                    raise ValueError("Video decoding failed. Try converting to MP4.")
            finally:
                finished.set()
                guard.join(timeout=1)
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    if cancel.is_set():
        raise Cancelled()
    if not detector.segments:
        raise ValueError("No valid video frames were decoded.")
    return (
        detector.finish(meta.get("video_end_us")),
        assets,
        detector.samples,
    )
