"""Bounded single-model worker: GPU work never blocks the ASGI event loop."""

import logging
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kiroku.markdown import render

log = logging.getLogger(__name__)


class Jobs:
    def __init__(self, engine, store):
        self.engine, self.store = engine, store
        self.pool = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="kiroku-inference"
        )
        self.slots = threading.BoundedSemaphore(4)
        self.items = {}
        self.lock = threading.RLock()

    def has_pending(self):
        with self.lock:
            return any(
                item["status"] in ("queued", "preparing", "transcribing")
                for item in self.items.values()
            )

    def update(self, id, **values):
        with self.lock:
            self.items[id].update(values)

    def get(self, id):
        with self.lock:
            item = self.items.get(id)
            return dict(item) if item else None

    def submit(self, id, source, title, language, hint, timestamps, autosave):
        with self.lock:
            # Bound completed in-memory transcripts as well as active inference.
            for key in list(self.items):
                if len(self.items) < 100:
                    break
                if self.items[key]["status"] in ("complete", "failed"):
                    del self.items[key]
            self.items[id] = {
                "id": id,
                "title": title,
                "status": "queued",
                "markdown": "",
                "error": None,
                "processed_seconds": 0,
                "duration_seconds": None,
                "progress": 0,
            }
        self.pool.submit(
            self._run, id, source, title, language, hint, timestamps, autosave
        )

    def _run(self, id, source: Path, title, language, hint, timestamps, autosave):
        wav = source.with_suffix(".wav")
        try:
            self.update(id, status="preparing")
            completed = subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-y",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-i",
                    str(source),
                    "-map",
                    "0:a:0",
                    "-vn",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    str(wav),
                ],
                check=False,
                capture_output=True,
                timeout=7200,
            )
            if completed.returncode:
                raise ValueError(
                    "This file has no readable audio track or is unsupported. Try converting it to WAV or MP4."
                )
            self.update(id, status="transcribing")

            def on_progress(partial, processed, duration):
                self.update(
                    id,
                    markdown=render(title, partial, timestamps)
                    if partial.get("segments")
                    else "",
                    processed_seconds=processed,
                    duration_seconds=duration,
                    progress=min(99, int(100 * processed / duration))
                    if duration
                    else 0,
                )

            result = self.engine.transcribe(
                wav, language, hint, on_progress=on_progress
            )
            markdown = render(title, result, timestamps)
            if autosave:
                self.store.save(id, title, markdown)
            self.update(
                id, status="complete", markdown=markdown, saved=autosave, progress=100
            )
        except Exception as exc:
            log.exception("Transcription failed: %s", id)
            self.update(id, status="failed", error=str(exc)[:500])
        finally:
            source.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)
            self.slots.release()
