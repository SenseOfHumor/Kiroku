"""Exercise actual model ownership, idle release and lazy reload in isolation."""

import os
import time
from pathlib import Path

from kiroku.runtime import InferenceRuntime


def main():
    runtime = InferenceRuntime(idle_seconds=2)
    runtime.start_watchdog()
    try:
        result = runtime.transcribe(Path("artifacts/model-life.wav"), "en", "Kiroku")
        assert result["segments"]
        pid = runtime.process.pid
        print("Inference process loaded:", pid, flush=True)
        deadline = time.monotonic() + 12
        while runtime.status()["resident"] and time.monotonic() < deadline:
            time.sleep(0.2)
        assert not runtime.status()["resident"]
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            print("Idle process terminated and reaped:", pid, flush=True)
        else:
            raise AssertionError("Model process still exists")
        runtime.transcribe(Path("artifacts/model-life.wav"), "en", "Kiroku")
        assert runtime.process.pid != pid
        print(
            "Next transcription loaded a new model process:",
            runtime.process.pid,
            flush=True,
        )
    finally:
        runtime.close()


if __name__ == "__main__":
    main()
