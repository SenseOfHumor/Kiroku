# Architecture

Kiroku is a local desktop service with a browser adapter. Startup is `python -m kiroku`; Uvicorn binds only to loopback. FastAPI validates inputs and owns HTTP responses, while the core modules can be hosted independently.

## Processing flow

A streamed upload receives a generated UUID filename, never a user-controlled filesystem path. A semaphore reserves one of four total job slots before writing media. The default upload limit is 2 GB. One worker converts the first audio track through FFmpeg to 16 kHz mono PCM, invokes the platform engine, formats recognized segments into Markdown, optionally persists the document, and removes intermediate media in a finally block. FFmpeg's allowed protocols are limited to local file and pipe inputs. Its conversion timeout is two hours.

## Inference contract

`Transcriber` accepts a local WAV path, language selection and vocabulary hint and returns a dictionary with language and timestamped text segments. Apple silicon uses MLX; other desktops use faster-whisper. Native hosting can replace this adapter without changing Markdown or storage. A single queue worker dispatches inference to one disposable spawned process, avoiding parallel MLX state mutation and duplicate model loading. CPU inference caches its model in the engine instance; MLX Whisper supplies its own model cache.

## Persistence contract

SQLite holds saved document IDs, titles, Markdown and UTC update times. Each saved document also has an atomic Markdown-file replacement keyed by UUID. These are two writes rather than a cross-resource transaction: a disk failure can leave the database and exported file out of sync. The UI reports save failure so the user can download a copy. Use the app as the library editor; external edits to `.md` files are not imported. Saved documents are durable; jobs are in memory, bounded to 100 recent entries. No queue recovery, cancellation, or distributed execution is claimed.

## Browser boundary

Static assets have no runtime CDN or framework dependency. All application requests are same origin. Server middleware verifies the Host and Origin and supplies a restrictive CSP. Preview creates text nodes rather than interpreting arbitrary HTML. The server intentionally has no user accounts and is unsuitable for exposure to untrusted users.

## Native macOS path

A future SwiftUI or Tauri shell can supervise this local service and reuse the API, while replacing browser save/download affordances with native file dialogs. Alternatively expose the core through native IPC. Add a per-launch random authentication token, explicit sidecar lifecycle, sandbox-aware storage, signing, notarization and dependency/model license packaging before distribution. The current application is a web app, not a native binary.

## Scaling beyond one desktop

Replace in-memory Jobs with durable job records and an external queue; dedicate inference workers per device; move Store behind a shared storage interface; add authentication, authorization, quotas and retention. Keep inference engines and the API separated. For local execution the bounded worker trades throughput for stable memory use. Uploads and inference are not instant: speed depends on recording length and hardware. No measured production throughput or accent benchmark is claimed.

## Incremental results and progress

The engine accepts an optional on_progress callback containing accumulated segments, processed seconds and total duration. Jobs publishes immutable Markdown snapshots under its existing lock. The browser polls job snapshots every 500 ms during a job, updates a native progress bar and read-only preview, and unlocks editing after completion. This is incremental delivery via polling, not a persistent SSE connection. The percentage measures audio coverage, not predicted wall-clock time; model warmup can take time at 0%. Completion is 100% only after final formatting and any requested autosave.

MLX decodes bounded 30-second core windows with two seconds of context on either side. Word timestamps assign overlap by midpoint and restore original recording offsets. This reduces repeated or cut words at boundaries, but is not an accuracy guarantee: independent windows can still differ in recognition and alignment. Automatic language detection is retained from the first window. Word alignment adds work; short clips emit their text only near completion. CPU faster-whisper uses its existing segment generator and reports original audio timestamps, including any silence gaps. Partial results remain in memory and are not autosaved; a failed job keeps its last partial Markdown available to the current browser for manual saving or download.

## Model resource lifetime

`InferenceRuntime` owns a spawned child process and a duplex pipe. Only the child imports inference implementations and loads model weights. It sends progress snapshots and final results to the queue worker. Browser activity is reported independently through POST /api/activity; status polls do not count. A one-second watchdog checks for 300 seconds without interaction, no active inference and no queued/preparing jobs. Completing a job starts a fresh idle interval.

Idle release asks the child to exit cleanly, joins it to reap the process, and closes the pipe/process handles. Terminate/kill are bounded fallbacks for a stuck process. Clean exit allows native caches, GPU allocations, Python model objects and library synchronization resources to be reclaimed together. A later job spawns and loads a new child. Shutdown waits for the queue, then closes the runtime. Unexpected channel failure discards the process before accepting another job to avoid stale responses crossing job boundaries.

The process boundary releases model-owned allocations rather than promising zero total machine resource use: web serving, browser memory, disk cache, saved transcripts and operating-system services still exist. Model files are not deleted. The watchdog's ordinary checking and graceful-exit overhead can add a few seconds after the five-minute deadline. The current release is local-only and uses one process per application instance.
