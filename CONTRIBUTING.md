# Contributing to Kiroku

Kiroku turns recordings into searchable, offline HTML with original frames, timestamped speech and playable audio. The source is public, but the project is **not open source**: [LICENSE](LICENSE) grants private, non-commercial evaluation and reserves modification/derivative rights. Obtain the maintainer's written permission before changing or submitting code. This guide does not expand the license or establish contribution/relicensing terms.

## Start with the result

Download the [synthetic HTML demo](https://github.com/SenseOfHumor/Kiroku/raw/refs/heads/main/docs/demo/kiroku-sample.html) and open it locally. Try search, frame timestamps and audio playback. You do not need Whisper installed to inspect this artifact.

## Set up a development checkout

After obtaining any required authorization:

```sh
git clone https://github.com/SenseOfHumor/Kiroku.git
cd Kiroku
uv sync --locked
uv run python -m kiroku
```

Use Python 3.12–3.14 and install FFmpeg **and FFprobe** on PATH. On macOS, `brew install uv ffmpeg` installs the command-line prerequisites. Open http://127.0.0.1:8765. Audio inference needs compatible local weights; the settings panel offers the existing explicit download. Silent visual processing and normal unit tests do not need model weights. Do not expose the local, single-user server publicly.

## Learn the stack in this order

1. **Python and uv:** Python runs the backend; `pyproject.toml` declares dependencies and `uv.lock` fixes their resolved versions. `uv run` executes in the managed environment.
2. **HTTP and FastAPI:** the browser sends requests to `kiroku/app.py`. Validation and local-origin checks happen before work enters the queue. `async` request handling does not make blocking inference safe on the event loop.
3. **FFmpeg and FFprobe:** probe actual streams and timestamps, normalize audio to mono 16 kHz PCM16, and decode video incrementally. Pass argument arrays, never shell-interpolated media paths.
4. **ASR adapters and processes:** Whisper runs through `engines/whisper.py`, inside `runtime.py`'s spawned owner process. MLX is the verified Apple silicon path; faster-whisper is the included non-Apple CPU adapter, still needing real-hardware validation.
5. **NumPy, SciPy and Pillow:** reduced-resolution SSIM/regional/color comparisons drive visual intervals; Pillow writes frames and a bounded preview atlas. No vision-language model is used.
6. **Browser JavaScript and CSS:** `web/app.js` owns audio editing; `visual.js` owns visual jobs/inspection; `workspace.js` owns Basic/Advanced disclosure. There is no frontend build or framework requirement.
7. **pytest, Ruff and Actions:** test behavior locally, keep formatting/lint clean, and verify both the test and actual CodeScan jobs.

## Follow the code map

| Concern | Entry point | Boundary to preserve |
| --- | --- | --- |
| Launch/configuration | `kiroku/__main__.py`, `config.py` | Localhost binding and explicit environment configuration |
| HTTP/API | `kiroku/app.py` | Validate, stream uploads, dispatch; no model work on event loop |
| Shared bounded queue | `kiroku/jobs.py` | Four shared active/waiting slots; one job at a time |
| Inference ownership | `kiroku/runtime.py` | One spawned model process, idle release, safe channel cleanup |
| Recognition | `kiroku/engines/whisper.py` | Native words, overlap ownership, honest model discovery |
| Audio records | `markdown.py`, `storage.py` | Deterministic formatting, atomic writes, closed SQLite connections |
| Probe/timeline | `visual/media.py` | Actual streams, shared origin, integer microseconds |
| Visual detection | `visual/detect.py` | Adjacent/reference comparison, bounded candidates, onset vs representative time |
| Alignment/manifest | `visual/document.py` | Each word exactly once or unmatched; coarse fallback labeled |
| Visual orchestration | `visual/jobs.py` | Concurrent workers, truthful progress, cancellation/partial results |
| Preview/playback | `visual/overview.py`, `visual/audio.py` | Preview downsampling never alters evidence; portable original-audio WAV |
| Exports | `visual/export.py` | One manifest, no repeat inference, escaped portable HTML/ZIP assets |
| Browser | `kiroku/web/` | Safe text nodes, persistent work across navigation, compact accessible controls |
| Security reporting | `security/` | All-severity gate; explicit production summary publication only |

See [architecture](docs/architecture.md), [visual pipeline](docs/visual-transcription.md), [schema](docs/visual-transcript.schema.json), [design system](DESIGN.md) and [security policy](SECURITY.md).

## Verify a change

```sh
uv run ruff check kiroku scripts security tests
uv run ruff format --check kiroku scripts security tests
uv run pytest -q
```

For optional browser/media checks:

```sh
uv run playwright install chromium webkit
uv run python scripts/offline_check.py
```

`offline_check.py` exercises the committed sample with no model inference. `browser_check.py`, `visual_check.py` and `runtime_check.py` need the installed model and documented synthetic fixtures; follow [validation](docs/validation.md). Real-model checks complement ordinary tests; they do not establish accent accuracy or universal throughput.

## Choose a first change

Start with a focused, authorized improvement: clearer error copy, a failing timing fixture, keyboard behavior, or an export-portability regression. Describe the current behavior, the desired behavior, its location and how to verify it. Ask before beginning broad architecture changes.

Preserve these invariants:

- Real inference progress only; no fabricated timer-based percentages.
- Native ASR content/timing retained; no proportional text splitting or invented summaries.
- Half-open visual intervals with explicit unmatched speech and exact-once ownership.
- One model owner, bounded jobs/decoding, and temporary-file cleanup on failure/cancellation.
- Local-only media handling, safe DOM text rendering and escaped exports.
- Full original export evidence despite a compact preview.
- Test fixtures must never publish production Actions summaries. Only the CodeScan CLI's explicit `--publish-summary` does so.

## Propose and review

1. Discuss the issue and secure the permission required by LICENSE.
2. Agree on a small scope and use a branch. Keep unrelated changes out.
3. Add a meaningful regression for changed behavior, not a test that simply repeats the implementation.
4. Run appropriate checks; record actual results and disclose skipped/unverified platforms.
5. Explain the trigger, before/after behavior, files affected and material limitations in the pull request.

Do not commit model weights, private recordings/transcripts, credentials, local caches or generated security reports. Use synthetic reproduction media. The maintainer must agree to contribution terms; submitting a suggestion does not automatically grant rights to modify or redistribute this proprietary project.
