"""Own model memory in an isolated, disposable inference process.

Ending the process releases its MLX/CTranslate2 model and GPU allocations,
including native caches that cannot be reliably cleared from a web process.
"""

import multiprocessing
import signal
import threading
import time
from collections.abc import Callable
from pathlib import Path

from kiroku.engines.whisper import Progress


def _inference_process(connection):
    # The server owns Ctrl+C shutdown and drains jobs before closing this child.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    # Imports and model loading happen only in the child, on first inference.
    from kiroku.engines.whisper import WhisperEngine

    engine = WhisperEngine()
    try:
        while True:
            command = connection.recv()
            if command is None:
                break
            audio, language, hint = command
            try:

                def progress(result, processed, duration):
                    connection.send(("progress", result, processed, duration))

                result = engine.transcribe(
                    Path(audio), language, hint, on_progress=progress
                )
                connection.send(("complete", result))
            except Exception as exc:
                connection.send(("error", str(exc)))
    except (EOFError, BrokenPipeError):
        pass
    finally:
        connection.close()


class InferenceRuntime:
    def __init__(self, idle_seconds: float = 300, clock: Callable = time.monotonic):
        self.idle_seconds = idle_seconds
        self.clock = clock
        self.lock = threading.RLock()
        self.last_activity = clock()
        self.active = False
        self.process = None
        self.connection = None
        self.stopping = threading.Event()
        self.watcher = None
        self.context = multiprocessing.get_context("spawn")
        self.pending_check: Callable[[], bool] = lambda: False

    def start_watchdog(self):
        if self.watcher is None:
            self.watcher = threading.Thread(
                target=self._watch, name="kiroku-idle", daemon=True
            )
            self.watcher.start()

    def touch(self):
        with self.lock:
            self.last_activity = self.clock()

    def status(self):
        with self.lock:
            return {
                "resident": bool(self.process and self.process.is_alive()),
                "active": self.active,
                "idle_timeout_seconds": self.idle_seconds,
            }

    def transcribe(
        self, audio: Path, language: str, hint: str, on_progress: Progress | None = None
    ) -> dict:
        with self.lock:
            if self.active:
                raise RuntimeError(
                    "The inference runtime is already processing a recording."
                )
            if self.stopping.is_set():
                raise RuntimeError("Kiroku is shutting down.")
            self.active = True
            self.last_activity = self.clock()
        try:
            with self.lock:
                if not self.process or not self.process.is_alive():
                    self._release()
                    parent, child = self.context.Pipe()
                    process = self.context.Process(
                        target=_inference_process,
                        args=(child,),
                        name="kiroku-model",
                        daemon=True,
                    )
                    try:
                        process.start()
                    except BaseException:
                        parent.close()
                        child.close()
                        raise
                    child.close()
                    self.connection, self.process = parent, process
                connection, process = self.connection, self.process
            connection.send((str(audio), language, hint))
            while True:
                if not connection.poll(0.5):
                    if not process.is_alive():
                        raise RuntimeError(
                            "The inference process stopped unexpectedly. Try the recording again."
                        )
                    continue
                message = connection.recv()
                if message[0] == "progress" and on_progress:
                    on_progress(*message[1:])
                elif message[0] == "complete":
                    return message[1]
                elif message[0] == "error":
                    raise RuntimeError(message[1])
        except (EOFError, BrokenPipeError, OSError) as exc:
            with self.lock:
                self._release()
            raise RuntimeError(
                "The inference process disconnected. Try the recording again."
            ) from exc
        except Exception:
            # Discard the channel after errors so a later job cannot read stale messages.
            with self.lock:
                self._release()
            raise
        finally:
            with self.lock:
                self.active = False
                self.last_activity = self.clock()

    def release_if_idle(self, jobs_pending: bool = False) -> bool:
        with self.lock:
            if (
                self.active
                or jobs_pending
                or self.clock() - self.last_activity < self.idle_seconds
            ):
                return False
            if self.process is None:
                return False
            self._release()
            return True

    def _release(self):
        """Called under lock; terminate the owner of all native model caches."""
        if self.process is not None:
            if self.process.is_alive() and self.connection is not None:
                try:
                    self.connection.send(None)
                except (BrokenPipeError, EOFError, OSError):
                    pass
            self.process.join(timeout=5)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(timeout=3)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(timeout=3)
            self.process.close()
            self.process = None
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def _watch(self):
        while not self.stopping.wait(1):
            self.release_if_idle(
                jobs_pending=self.pending_check()
                if hasattr(self, "pending_check")
                else False
            )

    def close(self):
        self.stopping.set()
        if self.watcher:
            self.watcher.join(timeout=2)
        with self.lock:
            self._release()
