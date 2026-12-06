import os
from pathlib import Path

import pytest

import kiroku.runtime as runtime_module
from kiroku.runtime import InferenceRuntime


def fake_worker(connection):
    """A real spawned process without heavyweight model dependencies."""
    try:
        while True:
            command = connection.recv()
            if command is None:
                break
            audio, language, hint = command
            result = {
                "language": language,
                "segments": [{"start": 0, "end": 1, "text": hint or "Hello"}],
            }
            connection.send(("progress", result, 1, 2))
            connection.send(("complete", result))
    except EOFError:
        pass


def test_idle_termination_releases_owner_and_next_job_reloads(monkeypatch):
    monkeypatch.setattr(runtime_module, "_inference_process", fake_worker)
    now = [0]
    runtime = InferenceRuntime(clock=lambda: now[0])
    updates = []
    try:
        result = runtime.transcribe(
            Path("/unused.wav"), "en", "Notes", lambda *args: updates.append(args)
        )
        assert result["segments"][0]["text"] == "Notes"
        assert updates and runtime.status()["resident"]
        pid = runtime.process.pid
        now[0] = 299
        assert not runtime.release_if_idle()
        now[0] = 300
        assert not runtime.release_if_idle(jobs_pending=True)
        runtime.active = True
        assert not runtime.release_if_idle()
        runtime.active = False
        assert runtime.release_if_idle()
        assert not runtime.status()["resident"] and runtime.connection is None
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
        runtime.transcribe(Path("/unused.wav"), "en", "Reloaded")
        assert runtime.process.pid != pid
    finally:
        runtime.close()


def test_real_user_activity_extends_idle_deadline(monkeypatch):
    monkeypatch.setattr(runtime_module, "_inference_process", fake_worker)
    now = [0]
    runtime = InferenceRuntime(clock=lambda: now[0])
    try:
        runtime.transcribe(Path("/unused.wav"), "en", "Hello")
        now[0] = 290
        runtime.touch()
        now[0] = 301
        assert not runtime.release_if_idle()
        now[0] = 590
        assert runtime.release_if_idle()
    finally:
        runtime.close()
