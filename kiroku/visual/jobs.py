"""Visual orchestration shares the existing bounded queue and model owner."""

import copy
import json
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kiroku.config import MODEL_REPO
from kiroku.visual.detect import analyze
from kiroku.visual.document import Manifest, align
from kiroku.visual.media import Cancelled, probe, run


class VisualJobs:
    def __init__(self, jobs, root: Path, model_ready):
        self.jobs, self.root, self.model_ready = jobs, root, model_ready
        root.mkdir(exist_ok=True)
        self.items, self.cancels = {}, {}
        self.export_lock = threading.Lock()
        self.lock = threading.RLock()
        # Incomplete result directories cannot be mistaken for saved results.
        for folder in root.iterdir():
            if folder.is_dir() and not (folder / "manifest.json").exists():
                shutil.rmtree(folder)

    def get(self, id):
        with self.lock:
            if id in self.items:
                return copy.deepcopy(self.items[id])
        path = self.root / id / "manifest.json"
        if path.is_file():
            manifest = json.loads(path.read_text())
            return {"id": id, "status": "ready", "manifest": manifest, "stages": {}}
        return None

    def update(self, id, **values):
        with self.lock:
            self.items[id].update(values)

    def stage(self, id, name, status, processed=None, total=None, **extra):
        with self.lock:
            old = self.items[id]["stages"].get(name, {})
            processed = max(old.get("processed_us") or 0, processed or 0)
            self.items[id]["stages"][name] = {
                "job_id": id,
                "stage": name,
                "status": status,
                "processed_us": processed,
                "total_us": total,
                "fraction": min(1, processed / total) if total else None,
                **extra,
            }

    def submit(self, id, source, filename, settings, language, hint):
        with self.lock:
            for key in list(self.items):
                if len(self.items) < 100:
                    break
                if self.items[key]["status"] in (
                    "ready",
                    "partial",
                    "failed",
                    "cancelled",
                ):
                    self.items.pop(key)
                    self.cancels.pop(key, None)
            self.items[id] = {"id": id, "status": "queued", "stages": {}, "error": None}
            self.cancels[id] = threading.Event()
        self.jobs.pool.submit(self._run, id, source, filename, settings, language, hint)

    def cancel(self, id):
        with self.lock:
            if id in self.cancels and self.items[id]["status"] not in (
                "ready",
                "partial",
                "failed",
                "cancelled",
            ):
                self.cancels[id].set()
                self.items[id]["status"] = "cancelling"

    def pending(self):
        with self.lock:
            return any(
                v["status"] not in ("ready", "partial", "failed", "cancelled")
                for v in self.items.values()
            )

    def _run(self, id, source, filename, settings, language, hint):
        directory = self.root / id
        directory.mkdir(exist_ok=True)
        cancel = self.cancels[id]
        started = time.monotonic()
        try:
            if cancel.is_set():
                raise Cancelled()
            self.update(id, status="validating")
            meta = probe(source, cancel)
            tracks = meta["audio_tracks"]
            if tracks and settings.audio_track >= len(tracks):
                raise ValueError(
                    "Selected audio track does not exist. Inspect the file and select another track."
                )
            selected = tracks[settings.audio_track] if tracks else None
            meta.update(
                filename=filename,
                audio_stream_index=selected["index"] if selected else None,
                audio_start_offset_us=selected["offset_us"] if selected else None,
            )
            self.update(id, status="running", source=meta)
            warnings = list(meta["warnings"])
            times = {}

            def visual():
                now = time.monotonic()
                self.stage(id, "visual", "running", total=meta["duration_us"])
                try:
                    result = analyze(
                        source,
                        meta,
                        settings,
                        directory,
                        cancel,
                        lambda stamp, count: self.stage(
                            id,
                            "visual",
                            "running",
                            stamp,
                            meta["duration_us"],
                            retained_frames=count,
                        ),
                    )
                    self.stage(
                        id,
                        "visual",
                        "complete",
                        meta["duration_us"],
                        meta["duration_us"],
                        retained_frames=len(result[0]),
                    )
                    return result
                except Exception as exc:
                    self.stage(
                        id,
                        "visual",
                        "cancelled" if cancel.is_set() else "failed",
                        error=str(exc),
                    )
                    raise
                finally:
                    times["visual_seconds"] = time.monotonic() - now

            def audio():
                now = time.monotonic()
                if not selected:
                    self.stage(id, "audio", "absent")
                    return {}, "absent"
                self.stage(id, "audio", "preparing", total=meta["duration_us"])
                try:
                    if not self.model_ready():
                        raise ValueError(
                            "Whisper model is unavailable. Download it in Model & storage settings and retry."
                        )
                    wav = directory / "work.wav"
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
                            "-map",
                            f"0:{selected['index']}",
                            "-vn",
                            "-ar",
                            "16000",
                            "-ac",
                            "1",
                            "-c:a",
                            "pcm_s16le",
                            str(wav),
                        ],
                        cancel,
                    )

                    def progress(raw, processed, duration):
                        if cancel.is_set():
                            raise Cancelled()
                        self.stage(
                            id,
                            "audio",
                            "running",
                            round(processed * 1e6),
                            round(duration * 1e6),
                        )
                        self.update(
                            id,
                            audio_preview="".join(
                                s["text"] for s in raw.get("segments", [])
                            ),
                        )

                    if cancel.is_set():
                        raise Cancelled()
                    result = self.jobs.engine.transcribe(
                        wav, language, hint, on_progress=progress
                    )
                    if cancel.is_set():
                        raise Cancelled()
                    if settings.include_audio:
                        (directory / "audio").mkdir(exist_ok=True)
                        run(
                            [
                                "ffmpeg",
                                "-nostdin",
                                "-v",
                                "error",
                                "-threads",
                                "2",
                                "-y",
                                "-i",
                                str(wav),
                                "-c:a",
                                "aac",
                                "-b:a",
                                "96k",
                                str(directory / "audio/source.m4a"),
                            ],
                            cancel,
                        )
                    self.stage(
                        id,
                        "audio",
                        "complete",
                        meta["duration_us"],
                        meta["duration_us"],
                    )
                    return result, "complete"
                except Cancelled:
                    self.stage(id, "audio", "cancelled")
                    raise
                except Exception as exc:
                    self.stage(id, "audio", "failed", error=str(exc))
                    warnings.append("Audio transcription failed: " + str(exc))
                    return {}, "failed"
                finally:
                    times["audio_seconds"] = time.monotonic() - now

            # One decoder + the sole existing inference owner. No duplicate models.
            visual_error = None
            if settings.sequential:
                try:
                    segments, assets, samples = visual()
                except Exception as exc:
                    visual_error = exc
                    segments, assets, samples = [], [], 0
                raw, audio_status = audio()
            else:
                with ThreadPoolExecutor(
                    max_workers=2, thread_name_prefix="kiroku-visual"
                ) as workers:
                    vf, af = workers.submit(visual), workers.submit(audio)
                    try:
                        segments, assets, samples = vf.result()
                    except Exception as exc:
                        visual_error = exc
                        segments, assets, samples = [], [], 0
                    raw, audio_status = af.result()
            if cancel.is_set():
                raise Cancelled()
            if visual_error:
                if not raw:
                    raise visual_error
                warnings.append(
                    "Visual analysis failed; audio-only partial result: "
                    + str(visual_error)
                )
            self.update(id, status="synchronizing")
            self.stage(id, "synchronization", "running")
            audio_path = directory / "audio/source.m4a"
            if audio_path.exists():
                assets.append(
                    {
                        "id": "audio-source",
                        "path": "audio/source.m4a",
                        "mime_type": "audio/mp4",
                        "size_bytes": audio_path.stat().st_size,
                        "start_us": meta["audio_start_offset_us"],
                    }
                )
            manifest = align(
                id, meta, settings, segments, assets, raw, warnings, audio_status
            ).model_dump()
            if visual_error:
                manifest["processing"]["status"] = "partial"
            manifest["processing"].update(
                asr_model=MODEL_REPO,
                diagnostics={
                    **times,
                    "wall_seconds": time.monotonic() - started,
                    "sample_count": samples,
                    "retained_frames": len(segments),
                    "sample_reduction_fraction": 1 - len(segments) / samples
                    if samples
                    else None,
                    "execution": "sequential resource fallback"
                    if settings.sequential
                    else "concurrent CPU visual + shared ASR runtime",
                },
            )
            manifest = Manifest.model_validate(manifest).model_dump()
            temp = directory / "manifest.tmp"
            temp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
            temp.replace(directory / "manifest.json")
            self.stage(id, "synchronization", "complete")
            self.update(
                id,
                status="partial"
                if manifest["processing"]["status"] == "partial"
                else "ready",
                manifest=manifest,
            )
        except Cancelled:
            self.update(id, status="cancelled")
            shutil.rmtree(directory, ignore_errors=True)
        except Exception as exc:
            self.update(id, status="failed", error=str(exc)[:500])
            shutil.rmtree(directory, ignore_errors=True)
        finally:
            source.unlink(missing_ok=True)
            (directory / "work.wav").unlink(missing_ok=True)
            self.jobs.slots.release()
