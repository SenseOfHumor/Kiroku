import subprocess

from kiroku.engines import whisper
from kiroku.jobs import Jobs
from kiroku.markdown import render
from kiroku.storage import Store


def test_markdown_preserves_words_and_groups_timestamps():
    result = {
        "language": "en",
        "segments": [
            {"start": 2, "end": 48, "text": "A meeting with **Maya**."},
            {"start": 49, "end": 55, "text": "Tomorrow at ten."},
        ],
    }
    text = render("Meeting <one>", result)
    assert "### 00:00:02" in text and "### 00:00:49" in text
    assert "\\*\\*Maya\\*\\*" in text and "<one>" not in text
    assert "### " not in render("Meeting", result, False)
    assert "No speech detected." in render("Silence", {"segments": []})


def test_persistence_survives_reopen_and_delete(tmp_path):
    s = Store(tmp_path)
    s.save("abc", "Notes", "# Notes\nHello")
    assert Store(tmp_path).get("abc")["markdown"] == "# Notes\nHello"
    assert (tmp_path / "transcripts/abc.md").read_text() == "# Notes\nHello"
    assert len(s.list()) == 1
    s.delete("abc")
    assert s.get("abc") is None
    assert not (tmp_path / "transcripts/abc.md").exists()


def test_model_detection_requires_weights(monkeypatch, tmp_path):
    monkeypatch.setattr(whisper, "MODEL_PATH", str(tmp_path))
    monkeypatch.setattr(whisper, "APPLE", True)
    (tmp_path / "config.json").write_text("{}")
    assert whisper.model_location() is None
    (tmp_path / "weights.npz").write_bytes(b"weights")
    assert whisper.model_location() == str(tmp_path)


def test_model_cache_uses_same_patterns_offline(monkeypatch, tmp_path):
    monkeypatch.setattr(whisper, "MODEL_PATH", None)
    monkeypatch.setattr(whisper, "APPLE", True)
    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "weights.npz").write_bytes(b"x")

    def snapshot(*args, **kwargs):
        assert kwargs["local_files_only"] is True
        assert kwargs["allow_patterns"] == ["config.json", "weights.npz"]
        return str(tmp_path)

    monkeypatch.setattr(whisper, "snapshot_download", snapshot)
    assert whisper.model_location() == str(tmp_path)


def test_failed_conversion_releases_capacity_and_cleans_media(tmp_path, monkeypatch):
    s = Store(tmp_path / "store")
    j = Jobs(None, s)
    source = tmp_path / "sample.media"
    source.write_bytes(b"invalid")
    j.slots.acquire()
    j.items["test"] = {"status": "queued"}
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1)
    )
    j._run("test", source, "Sample", "en", "", True, False)
    assert j.get("test")["status"] == "failed" and not source.exists()
    assert all(j.slots.acquire(blocking=False) for _ in range(4))
    j.pool.shutdown()


def test_overlap_words_are_owned_once_with_absolute_timestamps():
    # The same word is recognized in both overlapping windows at 30.2 s.
    first = [
        {
            "start": 29,
            "end": 31,
            "text": " hello world",
            "words": [
                {"start": 29, "end": 29.8, "word": " hello"},
                {"start": 30, "end": 30.4, "word": " world"},
            ],
        }
    ]
    second = [
        {
            "start": 1,
            "end": 3,
            "text": " hello world",
            "words": [
                {"start": 1, "end": 1.8, "word": " hello"},
                {"start": 2, "end": 2.4, "word": " world"},
            ],
        }
    ]
    a = whisper.owned_segments(first, 0, 0, 30)
    b = whisper.owned_segments(second, 28, 30, 60)
    assert a[0]["text"] == " hello"
    assert b[0]["text"] == " world"
    assert b[0]["start"] == 30
    assert b[0]["end"] == 30.4


def test_mlx_streams_before_completion_and_keeps_language(tmp_path, monkeypatch):
    import sys
    import types
    import wave

    path = tmp_path / "long.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 16000 * 62)
    calls = []

    def transcribe(samples, **options):
        calls.append(options)
        return {
            "language": "en",
            "segments": [
                {
                    "start": 3,
                    "end": 3.8,
                    "text": " hello",
                    "words": [{"start": 3, "end": 3.8, "word": " hello"}],
                }
            ],
        }

    monkeypatch.setitem(
        sys.modules, "mlx_whisper", types.SimpleNamespace(transcribe=transcribe)
    )
    monkeypatch.setattr(whisper, "model_location", lambda: "/model")
    monkeypatch.setattr(whisper, "APPLE", True)
    updates = []
    result = whisper.WhisperEngine().transcribe(
        path,
        "auto",
        "Names",
        lambda partial, done, total: updates.append(
            (len(partial["segments"]), done, total)
        ),
    )
    assert [u[1] for u in updates] == [0, 30, 60, 62]
    assert updates[1][0] > 0  # Real partial output before the final window.
    assert calls[0]["language"] is None and calls[1]["language"] == "en"
    assert [s["start"] for s in result["segments"]] == [3, 31, 61]


def test_worker_exposes_partial_progress_without_saving_partial(tmp_path, monkeypatch):
    class StreamingEngine:
        def transcribe(self, audio, language, hint, on_progress):
            result = {
                "language": "en",
                "segments": [{"start": 0, "end": 30, "text": "First window."}],
            }
            on_progress(result, 30, 60)
            partial = j.get("stream")
            assert partial["status"] == "transcribing" and partial["progress"] == 50
            assert (
                partial["processed_seconds"] == 30 and partial["duration_seconds"] == 60
            )
            assert "First window." in partial["markdown"]
            assert s.list() == []
            return result

    s = Store(tmp_path / "store")
    j = Jobs(StreamingEngine(), s)
    source = tmp_path / "source.media"
    source.write_bytes(b"x")
    j.items["stream"] = {"status": "queued"}
    j.slots.acquire()
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0)
    )
    j._run("stream", source, "Test", "en", "", True, True)
    assert j.get("stream")["progress"] == 100
    assert s.get("stream") is not None
    j.pool.shutdown()
