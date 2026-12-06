# Validation

## Current Loom-inspired workbench

The current build uses the supplied Loom analysis, a compact white/cobalt interface, local Plus Jakarta Sans, and Basic/Advanced modes. The older sections below record earlier builds; their dark-theme screenshots and historical test counts do not describe the current UI.

- 47 unit tests pass, including native timing/alignment, no-loss ownership, cancellation/partial results, bounded 2,000-frame atlas, WAV portability, legacy AAC compatibility, strict all-severity security gates and malformed scanner outputs.
- Audio browser regression verifies real MLX transcription, autosave/edit/copy/download, safe preview, library switching and preservation of current work when returning from Visual.
- Visual browser regression verifies model output, mode-toggle value retention, all frames within a non-scrolling overview, full-frame dialog, selected-frame announcement, search, default audio inclusion, prepared streaming downloads and confirmed deletion/cancellation.
- The committed HTML sample contains original synthetic lecture frames and actual local Whisper output. Chromium and WebKit both load it offline, play embedded PCM WAV, seek from the second frame at 5 seconds, search text and make zero external requests.
- Five desktop layout checks pass: 1366×768, 1280×720, 1440×900, 1024×768 and 1920×1080; mobile has no horizontal overflow. Primary text contrast is 5.20:1 by default and 7.09:1 on hover.
- Impeccable reviewed six actual Audio/Visual renders (1366×768, 1280×720 and mobile 390×844). Its three interaction findings were corrected and scored resolved at the reviewed scope.

Run `uv run pytest -q`, Ruff as listed in README, and optionally install Chromium/WebKit with `uv run playwright install chromium webkit`. Browser scripts are `scripts/browser_check.py`, `scripts/visual_check.py`, `scripts/layout_check.py` and `scripts/offline_check.py`. The first two require the already-installed model and synthetic smoke fixture below; the offline check uses the committed downloadable sample without inference.

`docs/visual-overview.png` and `docs/audio-studio.png` are actual local Chromium captures, with origins embedded in PNG metadata. The owl is the unchanged selected A1. Fonts include their original OFL notice. No replacement app mockup or new generated character art was used.

## Earlier validation history

Validated locally on Apple silicon macOS with 24 GB unified memory. Whisper large-v3 MLX weights were downloaded to the standard Hugging Face cache and exercised through the actual local API and browser. No cloud inference service was used.

## Checks completed

- Fourteen automated tests: Markdown preservation and timestamp grouping; saved-library reopen/delete; missing/incomplete local model detection; offline cache resolution with filtered model files; failed FFmpeg cleanup and queue-slot recovery; Host/Origin rejection; document validation/CRUD; missing-model upload guidance; empty/oversized uploads and full-queue handling; overlapping word ownership and absolute timestamps; progressive MLX windows and automatic language retention; partial progress snapshots without saving incomplete text.
- Ruff checks and formatting; JavaScript syntax check.
- Real AIFF inference through the full upload → FFmpeg → MLX → Markdown pipeline.
- Real MP4 browser flow: upload, vocabulary hint, inference, autosave, edit, safe HTML-as-text preview, Markdown download, library reload, deletion and missing-model setup prompt.
- Chromium render reviewed at desktop 1440 px and mobile 390 px, with no browser exceptions and no horizontal overflow. Touch controls receive larger hit targets and reduced-motion preferences are respected.

The synthetic voice correctly transcribed the test sentence except for initially spelling Kiroku as Kuroku. This is a smoke check, not an evaluation of heavy-accent accuracy. No representative accented recording was supplied. Intel/Linux/Windows inference adapters have not been run on their respective hardware; the ordinary tests do not load a model. The first-run prompt was exercised by intercepting the browser status response while preserving the installed weights.

## Reproduce

```sh
uv sync --locked
uv run ruff check kiroku scripts tests
uv run ruff format --check kiroku scripts tests
uv run pytest -q
uv run playwright install chromium
```

For the real-model browser check, run Kiroku in another terminal. On macOS, create an entirely synthetic fixture:

```sh
mkdir -p artifacts
say -o artifacts/smoke.aiff 'Welcome to Kiroku. This application transcribes audio privately on your computer. Please review the meeting notes and send the final document tomorrow.'
ffmpeg -nostdin -v error -y -f lavfi -i color=c=black:s=320x240:r=1 -i artifacts/smoke.aiff -c:v libx264 -c:a aac -shortest artifacts/smoke.mp4
uv run python scripts/browser_check.py
```

The browser check creates and deletes a synthetic saved document named smoke and writes local verification artifacts under the Git-ignored artifacts directory. It requires an already-installed model. Avoid editing the same test document concurrently.

## Visual provenance and finish review

`docs/banner.svg` and the legacy `kiroku/web/mark.svg` are original vector assets created for this project. The active logo is the user-selected generated owl A1, documented with its original prompt in docs/logo-candidates. `docs/studio.png` is a Chromium screenshot of this application's actual rendered interface, captured locally with Playwright; no generated photo or external illustration is used. The frontend guide is preserved as supplied in `docs/frontend-reference.md`.

Finish verdict: the requested local web workflow is implemented and the Apple silicon path is verified. The design follows the supplied dark surface ladder and restrained lavender, with English-only copy and a quiet transcript workspace. Remaining limits are accuracy variability, untested non-Apple hardware, and the explicitly single-desktop runtime described in the architecture notes. Native macOS packaging is a future integration.

## Live progress follow-up

A real 65-second synthetic recording was transcribed through the browser. Intermediate text and progress were observed at 46% (30/65 seconds) and 92% (60/65 seconds), followed by 100% completion. Both desktop and 390px mobile live states were visually inspected. Browser checks also confirmed read-only partial output, total-duration display, English-only interface text and no horizontal overflow or JavaScript errors. The original video/autosave/download/reload regression check still passes.

Reproduce after generating smoke.aiff above and starting the local app:

```sh
ffmpeg -nostdin -v error -y -stream_loop -1 -i artifacts/smoke.aiff -t 65 artifacts/stream-check.wav
uv run python scripts/streaming_check.py
```

Progress is based on completed audio coverage. MLX emits batches of approximately 30 seconds of source audio, not one word at a time. Independent overlapping-window inference and word alignment can change recognition and runtime relative to the original whole-file path; no accuracy or latency improvement is claimed.

## Compact layout, clipboard, logo and resource lifetime

- The rendered desktop fits 1280×720, 1366×768, 1440×900, 1024×768 and 1920×1080 without document scrolling; transcript content scrolls within its panel. Copy/save/download/transcribe controls remain in the viewport. Mobile 390px has no horizontal overflow.
- Browser testing confirms copied Markdown matches the editor exactly. Denied clipboard access switches to the editor and selects all text for keyboard copying.
- Exact five-minute deadline, activity reset, pending/active job protection and lazy reload are covered by tests using an injected monotonic clock and real spawned lightweight worker processes.
- A real MLX model run with a shortened two-second test deadline verifies the model-owning process exits and is reaped, then a second real transcription loads a different PID. This is the same lifecycle path used by the production 300-second deadline. Clean exit produces no resource-tracker semaphore warning.
- User selected generated owl A1. All six unchanged originals, corner assignments, 1254×1254 dimensions, palette and prompts are recorded in docs/logo-candidates/README.md and manifests. logo.webp and favicon-owl-a1.png are delivery-size derivatives only.
- Impeccable's detector found small text and CTA hover contrast issues; both were corrected. Its remaining advisory pairs global foreground with the accent token, while actual primary buttons use white on a darker lavender fill. No text is rendered on the raw accent token.

Additional checks:

```sh
uv run python scripts/layout_check.py
ffmpeg -nostdin -v error -y -i artifacts/smoke.aiff -ar 16000 -ac 1 artifacts/model-life.wav
uv run python -m scripts.runtime_check
```

## Final Impeccable maintenance

Doctor reports no findings, with rule registry validation available. Codex PostToolUse and Stop hooks are installed and enabled. DESIGN.md includes the complete observed color/type/radius ramps and a compact index; the full visual specification and five rendered component examples live in .impeccable. Reinstallable provider skills and local consent/runtime caches are ignored by Git. The build preference is code-first, following the user's delegated fast implementation direction.

The manual design scan reports no remaining findings. One file-scoped low-contrast exception records a proven false positive in the HTML scanner: the global body text is not drawn on the raw brand accent. The browser regression script now measures actual primary-button foreground/background contrast for both default and hover states, independently of that exception.
