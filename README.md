<div align="center">

<img src="kiroku/web/logo.webp" alt="Kiroku listening owl logo" width="64" height="64" />

<img src="docs/banner.svg" alt="Kiroku — Kiroku — A quiet place for every word" width="920" />

**Local transcription. Thoughtful Markdown. A little more clarity.**

Audio → words you can keep. Video → frames and words, together.

[Get started](#get-started) · [Model setup](#your-model-your-computer) · [Architecture](#built-to-grow) · [License](#license)

</div>

---

Kiroku is a standalone transcription studio for recordings, conversations, lectures, and interviews. Bring an audio or video file, let Whisper listen on your computer, then review, edit, and download a clean Markdown document.

The interface pairs Japanese restraint with a near-black workbench: quiet surfaces, generous space, and a single lavender accent. No account, subscription, API key, or cloud transcription service is required.

<img src="docs/studio.png" alt="Kiroku desktop studio: a local recording input beside the Markdown transcript workspace" width="1200" />

### What you can do

- **Bring your media.** MP3, WAV, M4A, FLAC, OGG, AAC, AIFF, MP4, MOV, MKV, WebM, AVI, and other formats supported by your FFmpeg installation. The Audio tool needs a readable audio track; the Visual tool also accepts silent video; encrypted/DRM media is unsupported.
- **Prioritize accuracy.** Full Whisper large-v3, explicit English selection, and vocabulary hints for names and specialist terms.
- **Watch words arrive.** A live preview grows as audio windows finish, with a percentage bar and processed/total audio duration. Text arrives in batches, not token by token; preparation is shown separately.
- **Keep readable records.** Title, language metadata, paragraph grouping, and optional timestamp headings. Formatting preserves recognized speech; it does not invent summaries, action items, or speaker identities.
- **Make it yours.** Edit Markdown, preview safely, copy the transcript as Markdown, save to the local library, or download a `.md` file.
- **Keep your resources.** After five minutes without website interaction or pending transcription, Kiroku exits the isolated model process. Model RAM and GPU allocations are released; the next recording reloads the weights automatically.
- **Choose what persists.** Autosave is off by default. Enable it to save completed transcripts and subsequent edits locally.
- **Stay on your machine.** Uploaded originals are processed locally and removed after the job. Visual frame/audio assets persist with saved visual results until deleted. First-time dependency and model downloads require internet; transcription does not.

## Get started

### 1. Install prerequisites

Use **Python 3.12–3.14**, [uv](https://docs.astral.sh/uv/getting-started/installation/), and [FFmpeg](https://ffmpeg.org/download.html). On macOS with Homebrew:

```sh
brew install uv ffmpeg
```

Apple silicon Macs use MLX GPU acceleration. Intel macOS, Linux, and Windows use faster-whisper with CPU int8 inference. The non-Apple adapter is included but has not been exercised on those platforms in this build. For Windows, run the commands in PowerShell with uv and FFmpeg on PATH.

### 2. Clone and install

```sh
git clone https://github.com/SenseOfHumor/Kiroku.git
cd Kiroku
uv sync --locked --no-dev
```

The project includes a lockfile. Model weights are downloaded separately and never committed to Git. Allow roughly **3 GB for the model**, additional disk space for dependencies and temporary decoded audio, and sufficient RAM. This build was tested on an Apple silicon Mac with 24 GB unified memory.

### 3. Open your studio

```sh
uv run --no-dev python -m kiroku
```

On macOS you can also double-click `launch.command`.

Open **[localhost:8765](http://127.0.0.1:8765)** in your browser. Keep the terminal running; press `Ctrl+C` to stop.

Kiroku checks for compatible local model weights. If absent, the **Model & storage settings** panel prompts you to download Whisper large-v3. Click the download button once and leave the app running. The interface updates when the model is ready.

Prefer to prepare the model from the terminal?

```sh
uv run --no-dev python -m scripts.download_model
```

### 4. Record → review → keep

1. Choose or drop an audio/video file.
2. Leave **English** selected for English speech with accents; use automatic detection for multilingual material.
3. Optionally add a short list of names, places, or domain vocabulary.
4. Choose timestamps and autosave, then select **Transcribe recording**.
5. Watch **Preview** fill as transcription progresses. Review the result or edit in **Markdown** once it finishes.
6. Select **Copy transcript**, **Download .md**, or **Save locally**.

Large-v3 is an accuracy-oriented choice, not a guarantee. Heavy accents, overlapping voices, background noise, music, and unusual names can still produce errors. Review important details. A vocabulary hint biases recognition; it is not a glossary correction engine. No speaker diarization or generated summary is included.

## Visual Transcription

Choose **Visual Transcription** in the sidebar to turn a video into a chronological visual record: original representative frames, timestamp ranges and aligned speech. Existing Audio Transcription remains available separately.

Select a video, inspect its streams, choose a preset and audio track, then create the transcript. Separate worker progress, cancellation, search and optional original audio playback keep the workflow clear. Video-only files work without Whisper; ASR failures yield explicitly labeled partial results.

Download a self-contained **HTML** file or portable **Markdown/JSON ZIP** bundles. Visual results persist locally until deleted; optional audio retention is explicit. No vision-language model, OCR or cloud service is required. The detector is optimized for slides and screen recordings, and may miss brief or subtle changes.

Read the [usage, architecture, schema, limits and validation notes](docs/visual-transcription.md). The default presets are tunable starting points, and all speech timestamps are estimates.

## Your model, your computer

| Platform | Engine | Default model |
| --- | --- | --- |
| Apple silicon macOS | MLX / Apple GPU | `mlx-community/whisper-large-v3-mlx` |
| Other supported desktops | faster-whisper / CPU int8 | `Systran/faster-whisper-large-v3` |

The MLX model is pinned to revision `49e6aa286ad60c14352c404340ded53710378a11`. The faster-whisper adapter currently follows the model repository's main revision. Models use Hugging Face's normal shared cache; existing matching downloads are reused.

Already have a model? Point Kiroku to its **directory**, before launch:

```sh
KIROKU_MODEL_PATH=/absolute/path/to/whisper-large-v3 uv run --no-dev python -m kiroku
```

On PowerShell, set `$env:KIROKU_MODEL_PATH = 'C:\path\to\model'` before launching. Apple silicon requires MLX `config.json` + `weights.npz`; other platforms require compatible CTranslate2 files including `config.json`, `model.bin`, and `tokenizer.json`. An OpenAI `.pt`, GGUF, or arbitrary safetensors file cannot be used directly. An incomplete override reports setup as missing; remove the variable to use the default download.

## Compact workspace

The desktop studio fits a standard laptop viewport, with actions kept visible and long transcripts scrolling inside their own pane. Names and vocabulary are available in an expandable section. Smaller screens use a stacked layout. The listening owl logo was selected by the user from [six generated candidates](docs/logo-candidates/README.md).

## Saving & privacy

| Item | Location / lifetime |
| --- | --- |
| Application data | `~/.local/share/kiroku` by default |
| Saved Markdown | `transcripts/<document-id>.md` inside the data directory |
| Saved library | `library.sqlite3` inside the data directory |
| Uploaded and decoded media | Temporary `uploads/` files; removed after processing; interrupted files cleaned at next launch |
| Unsaved results | Process memory, cleared on restart; at most 100 recent jobs retained |
| Model weights | Hugging Face's cache, separate from this repository |

Autosave writes when transcription completes and after a short pause while editing. The autosave preference is remembered in this browser. During transcription, the toggle is locked so that the selected persistence behavior stays explicit. Turning autosave off stops future automatic saves; it does not delete an existing saved copy. Use **Delete** to remove that copy and its Markdown file. Manual download is independent of the library and follows your browser's download settings.

The inference process is loaded only for transcription. Actual pointer, keyboard, scroll and focus activity refreshes its idle deadline; background status polling does not. No queued or active job is unloaded. Five idle minutes after the latest interaction or completed job, the process exits and the operating system reclaims its model allocations. Downloaded weights stay on disk; the lightweight web server and browser remain running. This does not mean zero total app or operating-system resource use.

The local server binds to `127.0.0.1` and rejects cross-origin browser requests. It has no multi-user authentication and is intended for a trusted local desktop. Do not expose it to the internet or bind it to a public interface. It does not encrypt saved files; normal operating-system disk protection applies.

Optional environment variables:

```sh
KIROKU_DATA_DIR=/path/to/private/folder
KIROKU_MODEL_PATH=/path/to/compatible/model
KIROKU_MAX_UPLOAD_MB=2048
```

Set variables in your shell before launch. Kiroku does not automatically load a `.env` file. Default upload limit is 2 GB; longer files also require temporary disk space for mono 16 kHz WAV audio.

## Built to grow

```text
kiroku/
├── app.py              Local HTTP adapter, validation, model setup
├── jobs.py             Bounded inference queue and media lifecycle
├── runtime.py          Isolated model process and five-minute idle release
├── config.py           Platform and local configuration
├── engines/whisper.py  Transcriber protocol and inference adapters
├── markdown.py         Deterministic transcript formatting
├── storage.py          SQLite library + atomic Markdown writes
└── web/                Dependency-free browser application
scripts/                Model download command
tests/                  API, formatting, persistence and worker tests
docs/                   Architecture, design reference and visual assets
```

The web UI is an adapter over the local API. Inference, formatting, and storage do not depend on a frontend framework. A future macOS app can host these services as a local sidecar, or replace the HTTP adapter with native IPC while retaining the core contracts. No native packaging is claimed in this version.

The current desktop runtime deliberately uses one inference worker and a queue of four active/waiting jobs to avoid loading multiple large models or exhausting GPU memory. HTTP handling remains responsive while inference runs. This is a scalable code boundary, not a distributed service: hosted multi-user deployment would require authentication, an external job queue, shared storage, and separate inference workers. See [architecture notes](docs/architecture.md).

## Development

```sh
uv sync --locked
uv run pytest -q
uv run python -m kiroku
```

No Node toolchain or frontend build is needed. Web assets are served directly; refresh after editing. API docs are available at `/docs` while the server runs. Run only one Kiroku process against a data directory. Stopping Kiroku waits for queued inference to finish; force-quitting can interrupt jobs. Saved documents survive, while unsaved jobs do not.

**Troubleshooting:** missing model → open model settings; failed download → check internet/free space and retry; no audio → verify the media contains a supported audio track; unexpected transcription → select the correct language and review the vocabulary hint; busy queue → let an existing job finish. CPU transcription on non-Apple systems may be substantially slower.

### Security scans

GitHub Actions includes Semgrep SAST, Trivy dependency vulnerability scans, an OSS/license inventory, and a CycloneDX SBOM. Every run provides downloadable HTML, Markdown, JSON, SARIF and CSV reports, retained for seven days. See [SECURITY.md](SECURITY.md) for policy, coverage, report access and runner-cost controls.

### Design tooling

The shared Impeccable configuration, Codex hooks, design tokens and component examples are committed. The full visual specification is in [.impeccable/design-full.md](.impeccable/design-full.md); DESIGN.md keeps a small index and machine-readable tokens.

To enable the same edit checks after cloning:

```sh
npx impeccable install --providers=codex --scope=project --yes
```

The installed skill files and per-developer consent/cache files stay local. Reload the coding-agent session after installation so it loads the hooks. The app itself needs none of this tooling to run. Browser validation in `scripts/layout_check.py` checks primary-button contrast in both default and hover states; the one documented HTML detector exception is a verified false pairing of the global text and brand colors.

## License

**Proprietary · all rights reserved.** This is source-available for evaluation under the narrow permission in [LICENSE](LICENSE); it is not open source. Redistribution, commercial use, hosted services, derivative distribution, sublicensing, and model training on this code are prohibited without the copyright holder's written permission. The copyright holder retains full rights to their own project.

Third-party libraries and model weights retain their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Kiroku's license applies to original Kiroku code and assets, not those dependencies or your transcripts.

---

<div align="center"><sub>Kiroku · Listen closely. Keep what matters.</sub></div>
