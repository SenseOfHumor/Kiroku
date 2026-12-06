import copy
import json
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from PIL import Image

from kiroku.visual.detect import Detector, analyze, distance
from kiroku.visual.document import Manifest, align
from kiroku.visual.export import export
from kiroku.visual.jobs import VisualJobs
from kiroku.visual.media import Cancelled, Settings, probe


def image(value):
    return Image.fromarray(np.full((120, 160, 3), value, dtype=np.uint8))


def detector(**settings):
    return Detector(Settings(periodic=0, **settings), lambda im, n: f"frame{n}")


def test_static_cursor_and_abrupt_repeated_slide():
    d = detector()
    for i in range(4):
        d.feed(i * 500000, image(40))
    cursor = np.asarray(image(40)).copy()
    cursor[5:7, 5:7] = 255
    d.feed(2000000, Image.fromarray(cursor))
    d.feed(2500000, image(40))
    assert len(d.segments) == 1
    d.feed(3000000, image(230))
    d.feed(3500000, image(230))
    assert d.segments[1]["start_us"] == 3000000
    assert d.segments[1]["representative_frame_us"] == 3500000
    d.feed(4000000, image(40))
    d.feed(4500000, image(40))
    assert len(d.finish(5000000)) == 3
    assert d.segments[-1]["end_us"] == 5000000
    assert (
        distance(
            np.zeros((10, 10), dtype=np.uint8), np.full((10, 10), 255, dtype=np.uint8)
        )
        > 0.9
    )


def test_regional_update_and_final_short_scene():
    d = detector()
    d.feed(0, image(100))
    changed = np.asarray(image(100)).copy()
    changed[30:60, 40:80] = 200
    d.feed(1000000, Image.fromarray(changed))
    d.feed(1500000, Image.fromarray(changed))
    assert len(d.segments) == 2
    d.feed(2000000, image(10))
    result = d.finish(2200000)
    assert len(result) == 3 and result[-1]["reason"] == "motion fallback"


def test_transient_animation_and_continuous_motion():
    d = detector()
    d.feed(0, image(10))
    d.feed(500000, image(200))
    d.feed(1000000, image(10))
    assert len(d.segments) == 1
    for i in range(3, 14):
        d.feed(i * 500000, image(30 if i % 2 else 240))
    assert any(s["reason"] == "motion fallback" for s in d.segments)


def test_periodic_is_explicit():
    d = Detector(Settings(periodic=1), lambda im, n: f"frame{n}")
    for i in range(5):
        d.feed(i * 500000, image(100))
    assert [s["reason"] for s in d.segments] == ["initial", "periodic", "periodic"]


def intervals():
    return [
        {
            "id": f"v{i}",
            "start_us": a,
            "end_us": b,
            "representative_frame_us": a,
            "image_asset_id": f"frame{i}",
            "word_ids": [],
            "asr_segment_ids": [],
            "text": "",
            "reason": "initial",
        }
        for i, (a, b) in enumerate([(0, 1000000), (1000000, 2000000)])
    ]


def test_alignment_boundary_gap_coarse_and_raw_preservation():
    raw = {
        "segments": [
            {
                "start": 0,
                "end": 2,
                "text": " Hello world.",
                "words": [
                    {"start": 0.5, "end": 1.5, "word": " Hello"},
                    {"start": 1.5, "end": 1.8, "word": " world."},
                ],
            },
            {"start": 3, "end": 4, "text": "outside"},
            {"start": 0, "end": 0.5, "text": "coarse"},
        ]
    }
    original = copy.deepcopy(raw)
    doc = align(
        "test",
        {"audio_start_offset_us": 0},
        Settings(),
        intervals(),
        [
            {
                "id": f"frame{i}",
                "path": f"frames/{i}.webp",
                "mime_type": "image/webp",
                "size_bytes": 1,
            }
            for i in range(2)
        ],
        raw,
        [],
        "complete",
    )
    assert doc.visual_segments[0]["text"] == "coarse"
    assert doc.visual_segments[1]["text"] == "Hello world."
    assert doc.unmatched_speech[0]["text"] == "outside"
    assert doc.processing["alignment_granularity"] == "mixed"
    assert raw == original
    data = doc.model_dump()
    data["visual_segments"][0]["word_ids"] = ["w000000"]
    with pytest.raises(ValueError):
        Manifest.model_validate(data)


def test_audio_offset_and_unmatched_words():
    raw = {
        "segments": [
            {
                "start": 0,
                "end": 1,
                "text": "Late",
                "words": [{"start": 0, "end": 1, "word": "Late"}],
            }
        ]
    }
    doc = align(
        "test",
        {"audio_start_offset_us": 3000000},
        Settings(),
        intervals(),
        [
            {
                "id": f"frame{i}",
                "path": f"frames/{i}.webp",
                "mime_type": "image/webp",
                "size_bytes": 1,
            }
            for i in range(2)
        ],
        raw,
        [],
        "complete",
    )
    assert doc.words[0]["start_us"] == 3000000
    assert len(doc.unmatched_speech) == 1


@pytest.fixture
def video(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg unavailable")
    target = tmp_path / "fixture.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=white:s=160x120:r=10:d=2",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=160x120:r=10:d=2",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0[v]",
            "-map",
            "[v]",
            "-c:v",
            "libx264",
            str(target),
        ],
        check=True,
    )
    return target


def test_real_decode_pts_and_exports(video, tmp_path):
    cancel = threading.Event()
    meta = probe(video, cancel)
    assert meta["audio_tracks"] == [] and meta["duration_us"] == 4000000
    directory = tmp_path / "result"
    directory.mkdir()
    progress = []
    segments, assets, samples = analyze(
        video, meta, Settings(), directory, cancel, lambda t, n: progress.append(t)
    )
    assert samples == 8 and len(segments) == 2
    assert segments[1]["start_us"] == 2000000
    assert assets[0]["width"] == 160
    doc = align(
        "test",
        {**meta, "filename": "<script>alert(1)</script>"},
        Settings(),
        segments,
        assets,
        {},
        [],
        "absent",
    ).model_dump()
    html = export(directory, doc, "html").read_text()
    assert "data:image/webp;base64," in html
    assert "<script>alert" not in html and "&lt;script&gt;" in html
    for kind in ("markdown", "json"):
        path = export(directory, doc, kind)
        with zipfile.ZipFile(path) as archive:
            body = json.loads(archive.read("manifest.json"))
            for asset in body["assets"]:
                assert asset["path"] in archive.namelist()
            if kind == "markdown":
                assert "report.md" in archive.namelist()
    assert progress == sorted(progress)


def test_no_video_corrupt_and_cancel(video, tmp_path):
    with pytest.raises(ValueError):
        probe(tmp_path / "missing.mp4", threading.Event())
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(Cancelled):
        analyze(
            video,
            probe(video, threading.Event()),
            Settings(),
            tmp_path,
            cancel,
            lambda *args: None,
        )
    path = tmp_path / "audio.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.1", str(path)],
        check=True,
    )
    with pytest.raises(ValueError, match="No video"):
        probe(path, threading.Event())


class FakeJobs:
    def __init__(self, engine):
        self.engine = engine
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.slots = threading.BoundedSemaphore(4)


def wait(jobs, id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        item = jobs.get(id)
        if item["status"] in ("ready", "partial", "failed", "cancelled"):
            return item
        time.sleep(0.02)
    raise AssertionError("Job did not finish")


def test_orchestrated_visual_only_and_persistence(video, tmp_path):
    jobs = FakeJobs(None)
    root = tmp_path / "results"
    visual = VisualJobs(jobs, root, lambda: False)
    id = str(uuid.uuid4())
    jobs.slots.acquire()
    visual.submit(id, video, "fixture.mp4", Settings(), "en", "")
    item = wait(visual, id)
    assert item["status"] == "ready", item
    assert item["manifest"]["processing"]["asr_status"] == "absent"
    assert not video.exists()
    assert VisualJobs(jobs, root, lambda: False).get(id)["manifest"] == item["manifest"]
    jobs.pool.shutdown()


def test_settings_reject_nonfinite():
    for value in (float("nan"), float("inf"), 0, 100):
        with pytest.raises(ValueError):
            Settings(fps=value)


def test_pts_offsets_variable_rate_and_unknown_duration(video, tmp_path):
    offset = tmp_path / "offset.mkv"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(video),
            "-vf",
            "setpts=PTS+5/TB",
            "-c:v",
            "libx264",
            "-fps_mode",
            "passthrough",
            str(offset),
        ],
        check=True,
    )
    meta = probe(offset, threading.Event())
    directory = tmp_path / "offset-result"
    directory.mkdir()
    segments, _, _ = analyze(
        offset, meta, Settings(), directory, threading.Event(), lambda *args: None
    )
    assert meta["timeline_origin_us"] == 5000000
    assert meta["duration_us"] == 4000000
    assert segments[-1]["end_us"] == 4000000
    assert segments[0]["start_us"] == 0
    vfr = tmp_path / "vfr.mkv"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(video),
            "-vf",
            "select='not(mod(n,3))'",
            "-fps_mode",
            "vfr",
            "-c:v",
            "libx264",
            str(vfr),
        ],
        check=True,
    )
    meta = probe(vfr, threading.Event())
    meta["duration_us"] = None
    meta["video_end_us"] = None
    directory = tmp_path / "vfr-result"
    directory.mkdir()
    segments, _, _ = analyze(
        vfr, meta, Settings(fps=5), directory, threading.Event(), lambda *args: None
    )
    assert segments[1]["start_us"] == 2100000
    assert segments[-1]["end_us"] is None
    assert segments[-1]["coverage_end_us"] > segments[-1]["start_us"]


def test_slow_accumulation():
    d = detector(threshold=0.18)
    d.feed(0, image(80))
    for i in range(1, 30):
        d.feed(i * 500000, image(80 + i * 3))
    assert len(d.finish(15000000)) > 1
    assert any(s["reason"] in ("accumulated", "regional") for s in d.segments[1:])


def test_concurrent_workers_and_partial_audio_failure(video, tmp_path, monkeypatch):
    import kiroku.visual.jobs as module

    active = threading.Event()

    def visual(source, meta, settings, directory, cancel, progress):
        active.set()
        time.sleep(0.15)
        return (
            intervals(),
            [
                {
                    "id": f"frame{i}",
                    "path": f"frames/{i}.webp",
                    "mime_type": "image/webp",
                    "size_bytes": 1,
                }
                for i in range(2)
            ],
            2,
        )

    class Engine:
        def transcribe(self, *args, **kwargs):
            assert active.wait(2)
            raise ValueError("Synthetic ASR failure")

    # Supply a selected audio stream without requiring the model.
    metadata = probe(video, threading.Event())
    metadata["audio_tracks"] = [{"index": 1, "offset_us": 200000, "language": "en"}]
    monkeypatch.setattr(module, "probe", lambda *args: metadata)
    monkeypatch.setattr(module, "analyze", visual)
    monkeypatch.setattr(module, "run", lambda *args: None)
    jobs = FakeJobs(Engine())
    visual = VisualJobs(jobs, tmp_path / "partial", lambda: True)
    id = str(uuid.uuid4())
    jobs.slots.acquire()
    visual.submit(id, video, "fixture", Settings(), "en", "")
    item = wait(visual, id)
    assert item["status"] == "partial"
    assert item["stages"]["audio"]["status"] == "failed"
    assert item["manifest"]["processing"]["warnings"]
    assert item["manifest"]["source"]["audio_start_offset_us"] == 200000
    jobs.pool.shutdown()


def test_cancellation_waits_for_workers_cleans_and_retry(video, tmp_path, monkeypatch):
    import kiroku.visual.jobs as module

    started = threading.Event()

    def blocking(source, meta, settings, directory, cancel, progress):
        started.set()
        assert cancel.wait(3)
        raise Cancelled()

    monkeypatch.setattr(module, "analyze", blocking)
    jobs = FakeJobs(None)
    visual = VisualJobs(jobs, tmp_path / "cancel", lambda: False)
    id = str(uuid.uuid4())
    jobs.slots.acquire()
    visual.submit(id, video, "fixture", Settings(), "en", "")
    assert started.wait(3)
    visual.cancel(id)
    assert visual.get(id)["status"] == "cancelling"
    assert wait(visual, id)["status"] == "cancelled"
    assert not (visual.root / id).exists() and not video.exists()
    assert jobs.slots.acquire(blocking=False)
    jobs.slots.release()
    jobs.pool.shutdown()


def test_visual_failure_retains_audio_unmatched(video, tmp_path, monkeypatch):
    import kiroku.visual.jobs as module

    metadata = probe(video, threading.Event())
    metadata["audio_tracks"] = [{"index": 1, "offset_us": 0, "language": "en"}]
    monkeypatch.setattr(module, "probe", lambda *args: metadata)
    monkeypatch.setattr(module, "run", lambda *args: None)
    monkeypatch.setattr(
        module,
        "analyze",
        lambda *args: (_ for _ in ()).throw(ValueError("Synthetic visual failure")),
    )

    class Engine:
        def transcribe(self, *args, **kwargs):
            return {"segments": [{"start": 0, "end": 1, "text": "preserved"}]}

    jobs = FakeJobs(Engine())
    visual = VisualJobs(jobs, tmp_path / "audio-only", lambda: True)
    id = str(uuid.uuid4())
    jobs.slots.acquire()
    visual.submit(id, video, "fixture", Settings(sequential=True), "en", "")
    result = wait(visual, id)
    assert result["status"] == "partial", result
    assert result["manifest"]["unmatched_speech"][0]["text"] == "preserved"
    jobs.pool.shutdown()


def test_api_upload_probe_export_delete_and_invalid_settings(
    video, tmp_path, monkeypatch
):
    from fastapi.testclient import TestClient

    import kiroku.app as module

    visual = VisualJobs(module.jobs, tmp_path / "api-results", lambda: False)
    monkeypatch.setattr(module, "visual_jobs", visual)
    client = TestClient(module.app)
    payload = video.read_bytes()
    result = client.post("/api/visual/probe", files={"file": ("fixture.mp4", payload)})
    assert result.status_code == 200 and result.json()["width"] == 160
    bad = client.post(
        "/api/visual/jobs",
        files={"file": ("fixture.mp4", payload)},
        data={"settings": '{"fps":100}'},
    )
    assert bad.status_code == 422
    response = client.post("/api/visual/jobs", files={"file": ("fixture.mp4", payload)})
    assert response.status_code == 202, response.text
    id = response.json()["id"]
    item = wait(visual, id)
    assert item["status"] == "ready", item
    assert client.get(f"/api/visual/jobs/{id}/assets/frame0000").status_code == 200
    assert client.get(f"/api/visual/jobs/{id}/assets/unknown").status_code == 404
    assert client.get(f"/api/visual/jobs/{id}/export/html").status_code == 200
    prepared = client.post(f"/api/visual/jobs/{id}/export/html")
    assert prepared.status_code == 200
    downloaded = client.get(prepared.json()["url"])
    assert (
        downloaded.status_code == 200
        and "attachment" in downloaded.headers["content-disposition"]
    )
    assert client.get(f"/api/visual/jobs/{id}/export/evil").status_code == 422
    assert any(x["id"] == id for x in client.get("/api/visual/library").json())
    assert client.delete(f"/api/visual/jobs/{id}").status_code == 204
    assert client.get(f"/api/visual/jobs/{id}").status_code == 404
    assert not list(module.uploads.glob("*.media"))


def test_color_only_update_and_final_boundary():
    d = detector()
    red = Image.new("RGB", (160, 120), (255, 0, 0))
    green = Image.new("RGB", (160, 120), (0, 130, 0))
    assert (
        abs(np.asarray(red.convert("L")).mean() - np.asarray(green.convert("L")).mean())
        < 1
    )
    d.feed(0, red)
    d.feed(1000000, green)
    d.feed(1500000, green)
    assert len(d.segments) == 2
    raw = {
        "segments": [
            {
                "start": 1.9,
                "end": 2.1,
                "text": "exact final",
                "words": [{"start": 1.9, "end": 2.1, "word": "exact final"}],
            }
        ]
    }
    assets = [
        {
            "id": f"frame{i}",
            "path": f"frames/{i}.webp",
            "mime_type": "image/webp",
            "size_bytes": 1,
        }
        for i in range(2)
    ]
    result = align("test", {}, Settings(), intervals(), assets, raw, [], "complete")
    assert result.unmatched_speech[0]["text"] == "exact final"


def test_portable_audio_embeds_pcm_and_migrates_saved_aac(tmp_path):
    import base64
    import io
    import re
    import wave

    from kiroku.visual.audio import portable_audio

    directory = tmp_path / "audio-result"
    (directory / "audio").mkdir(parents=True)
    source = directory / "audio/source.wav"
    with wave.open(str(source), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 16000)
    asset = {
        "id": "audio-source",
        "path": "audio/source.wav",
        "mime_type": "audio/wav",
        "size_bytes": source.stat().st_size,
        "start_us": 250000,
    }
    assert portable_audio(directory, asset) == asset
    doc = align(
        "audio", {"filename": "Sample"}, Settings(), [], [asset], {}, [], "complete"
    ).model_dump()
    report = export(directory, doc, "html", True).read_text()
    encoded = re.search(r"data:audio/wav;base64,([^\"]+)", report)[1]
    with wave.open(io.BytesIO(base64.b64decode(encoded))) as wav:
        assert wav.getframerate() == 16000 and wav.getnframes() == 16000
    assert doc["assets"][0]["path"] == "audio/source.wav"
    if shutil.which("ffmpeg"):
        aac = directory / "audio/old.m4a"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-c:a", "aac", str(aac)],
            check=True,
        )
        legacy = {
            **asset,
            "path": "audio/old.m4a",
            "mime_type": "audio/mp4",
            "size_bytes": aac.stat().st_size,
        }
        converted = portable_audio(directory, legacy)
        assert converted["mime_type"] == "audio/wav" and converted["start_us"] == 250000
        assert (directory / converted["path"]).read_bytes().startswith(b"RIFF")


def test_contact_sheet_is_bounded_for_many_frames(tmp_path):
    from kiroku.visual.overview import create_overview

    (tmp_path / "frames").mkdir()
    image(80).save(tmp_path / "frames/frame.webp")
    manifest = {
        "visual_segments": [{"image_asset_id": "same"} for _ in range(2000)],
        "assets": [{"id": "same", "path": "frames/frame.webp"}],
    }
    path = create_overview(tmp_path, manifest)
    with Image.open(path) as overview:
        assert overview.size == (1280, 720)
    assert path.stat().st_size < 100000
    assert create_overview(tmp_path, manifest) == path
