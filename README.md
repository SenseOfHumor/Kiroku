<div align="center">

<img src="kiroku/web/logo.webp" alt="Kiroku listening owl" width="64" height="64" />

# Kiroku

**Keep the whole picture.**

Local audio and visual transcription. Original evidence, portable records.

[Try the demo](#demo) · [Quick start](#quick-start) · [Privacy](#privacy) · [Engineering quality](#engineering-quality)

</div>

## Introduction

Kiroku turns recordings into useful records **on your computer**. Transcribe audio into editable Markdown, or turn a video into a timeline of original frames and aligned speech. Search, review, listen, and export a self-contained HTML file. No account, API key, or cloud inference required.

## Demo

### A whole recording, at a glance

<img src="docs/visual-overview.png" alt="Kiroku’s white and cobalt visual studio: Basic and Advanced controls beside a compact contact sheet, selected transcript and audio player" width="1200" />

**[Download the sample HTML](https://github.com/SenseOfHumor/Kiroku/raw/refs/heads/main/docs/demo/kiroku-sample.html)** · [View the sample file](docs/demo/kiroku-sample.html)

Save the HTML and open it in your browser. It includes two original frames, a real local Whisper transcript, search, timestamp navigation, and embedded playable audio. Everything works offline. The source is a clearly labeled synthetic lecture; it contains no private recording. The file is approximately **463 KiB**.

### Audio, without the clutter

<img src="docs/audio-studio.png" alt="Kiroku audio studio with a local recording input, Basic and Advanced modes, editable transcript and copy/save/download actions" width="1200" />

The visual workspace is a bounded **overview**, not a long document. Every retained frame fits in the contact sheet. Select one to read a short excerpt; open its full frame and transcript only when you need them. Complete exports retain the full-resolution frames and all recognized speech.

## Why Kiroku?

A conventional transcript captures words and loses much of what made a video useful: a slide changing, a chart appearing, a demonstration moving to another screen. A timestamp alone does not show what the speaker was pointing at.

Kiroku keeps those pieces together. Meaningful visual changes define intervals; original ASR words are assigned by their timestamps. The result preserves evidence rather than inventing a summary. Silent intervals retain their frames, and speech outside visual coverage remains accessible.

## Capabilities

| | Audio transcription | Visual transcription |
| --- | --- | --- |
| Input | Audio or video with a readable audio track | Video, including silent video |
| Processing | Local Whisper large-v3 | Deterministic visual detection alongside the same ASR runtime |
| Review | Live preview, Markdown editing, copy | All-frame overview, search, frame detail, original audio |
| Controls | Basic: language and autosave; Advanced: vocabulary and timestamps | Basic: recording type, language and audio retention; Advanced: track selection and detection tuning |
| Output | Markdown download or local save | Offline HTML, Markdown ZIP, JSON ZIP |
| Persistence | Optional autosave; manual save available | Frames, manifest and retained audio saved locally until deleted |

Common formats include MP3, WAV, M4A, FLAC, AIFF, MP4, MOV, MKV and WebM, subject to the installed FFmpeg decoder. Video files are probed for actual streams. Encrypted/DRM media is unsupported. The app does not generate summaries, recognize speakers, or perform OCR.

## Architecture

```mermaid
flowchart LR
    Video[Local video] --> Probe[Probe and shared timeline]
    Probe --> Visual[CPU visual analysis]
    Probe --> ASR[Existing local Whisper runtime]
    Visual --> Join[Temporal alignment]
    ASR --> Join
    Join --> Manifest[Validated versioned manifest]
    Manifest --> Overview[Compact overview and inspector]
    Manifest --> Export[HTML / Markdown / JSON]
```

Visual decoding and ASR overlap within one job; a sequential mode is available for resource contention. A single shared inference owner prevents duplicate large-model allocations. The existing queue accepts at most four active/waiting jobs, with one job running at a time.

Visual detection compares adjacent and retained-reference frames using SSIM, persistent regional differences and color change. Native presentation timestamps preserve variable-frame-rate timing. Word midpoints choose exactly one half-open visual interval; when word timing is unavailable, whole ASR segments use maximum temporal overlap. Original adapter output and unmatched speech remain in the canonical document.

FastAPI and the dependency-free browser UI are adapters around separate media, detection, ASR, alignment, storage and export modules. A native macOS host can reuse those boundaries; native packaging is not implemented yet. See [architecture](docs/architecture.md), [visual pipeline details](docs/visual-transcription.md), and the [JSON Schema](docs/visual-transcript.schema.json).

## Benchmarks

Actual local validation on an **Apple silicon Mac with 24 GB unified memory**, using **MLX Whisper large-v3** with the model already resident:

| Measurement | Narrated synthetic lecture |
| --- | ---: |
| Source duration / resolution | 10 s / 1280 × 720 |
| Configured sampling | 2 fps |
| Analyzed samples / retained frames | 20 / 2 |
| Reduction relative to analyzed samples | 90% |
| Known / detected visual boundary | 5.000 s / 5.000 s |
| Visual processing | 0.607 s |
| Audio processing and WAV retention | 1.479 s |
| Total wall time | 1.503 s |
| Self-contained sample HTML | 474,329 bytes |

These are fixture measurements, not an accuracy benchmark or a universal throughput claim. Cold model loading adds time. No concurrency speedup over sequential processing is claimed. Peak RAM/GPU usage and actual total decoded-frame count were not instrumented. Earlier fixtures and reproduction notes are documented in [validation](docs/validation.md) and [visual transcription](docs/visual-transcription.md).

## Quick start

Requirements: **Python 3.12–3.14**, [uv](https://docs.astral.sh/uv/getting-started/installation/), and [FFmpeg with FFprobe](https://ffmpeg.org/download.html). On macOS:

```sh
brew install uv ffmpeg
git clone https://github.com/SenseOfHumor/Kiroku.git
cd Kiroku
uv sync --locked --no-dev
uv run --no-dev python -m kiroku
```

Open **[localhost:8765](http://127.0.0.1:8765)**. Keep the terminal running. You can also double-click `launch.command` on macOS.

1. Open **Model & storage settings** and download Whisper large-v3 if prompted. Allow roughly 3 GB for its weights, plus dependencies and working disk space.
2. Choose **Audio transcription** or **Visual transcription**, then select a recording.
3. Start in **Basic** mode. Open **Advanced** only to fine-tune recognition or visual detection.
4. Review the result, then copy, save, or download it. Visual exports include audio by default when it was retained; you can explicitly turn inclusion off.

Apple silicon uses MLX GPU inference. Other platforms use the included faster-whisper CPU int8 adapter. Their real-hardware inference has not yet been validated. Silent visual jobs do not require a Whisper model.

Compatible local weights can be selected with `KIROKU_MODEL_PATH`; the Apple adapter requires MLX files, while the other adapter requires CTranslate2 files. Download from the terminal with `uv run --no-dev python -m scripts.download_model`. See [setup and troubleshooting](docs/architecture.md) for configuration boundaries and [visual troubleshooting](docs/visual-transcription.md#failure-and-recovery).

## Privacy

Inference and media analysis run locally. Kiroku does not send recordings, transcripts, or model outputs to a transcription service. Initial dependency and explicit model downloads require internet; normal use does not. Fonts are bundled and never fetched by the browser.

| Data | Storage and lifetime |
| --- | --- |
| Source upload / working WAV | Temporary; removed after processing or cancellation |
| Saved audio transcripts | Local SQLite library and Markdown files; optional autosave starts off |
| Visual results | Local manifest, original selected frames, compact overview and optional original-audio WAV; retained until deleted |
| Model weights | Normal Hugging Face cache, separate from the repository |
| Default application data | `~/.local/share/kiroku` |

After five minutes without website activity or queued/running transcription, the isolated model process exits and releases its RAM/GPU allocations. The lightweight server and browser remain open; weights remain on disk.

Set `KIROKU_DATA_DIR`, `KIROKU_MODEL_PATH`, or `KIROKU_MAX_UPLOAD_MB` before launching to override defaults. No `.env` file is loaded automatically. Saved files are not encrypted by the app. The server binds to loopback and blocks cross-origin requests; it is a trusted single-user desktop application, not an authenticated hosted service.

## Engineering quality

- **49 automated tests** cover timing, ownership, detection, persistence, cancellation, partial failures, portable exports, model lifecycle and security reporting. Normal tests do not download or load a model.
- **Real-model browser checks** exercise both tools, clipboard/editing, compact layouts, all-frame preview, offline export playback and seeking.
- **GitHub Actions** runs Ruff and pytest, then Semgrep SAST, Trivy dependency scans, OSS/license inventory and CycloneDX generation.
- **One comprehensive CodeScan report** contains every finding, the complete inventory/SBOM, scanner health and embedded raw evidence. All finding severities and unknown licenses fail the gate. Scanner or coverage failures cannot pass silently. See [Actions](https://github.com/SenseOfHumor/Kiroku/actions) and [security policy](SECURITY.md).
- **Bounded CI costs:** no schedules or model downloads; standard Linux runners, short job timeouts, cancelled superseded runs and seven-day report retention.

Run the checks locally:

```sh
uv sync --locked
uv run ruff check kiroku scripts security tests
uv run ruff format --check kiroku scripts security tests
uv run pytest -q
```

No Node toolchain is needed to run Kiroku. Optional browser checks use Playwright; see [validation](docs/validation.md). The interface follows the supplied [Loom design analysis](docs/design-loom-reference.md), with accessible text contrast and a self-hosted OFL font. This is an independent project, not affiliated with Loom.

**License:** [Proprietary evaluation license](LICENSE), not open source. Kiroku uses open-source dependencies under their own licenses; see [third-party notices](THIRD_PARTY_NOTICES.md). The proprietary license does not claim ownership of your transcripts or third-party components.

## Limitations

- **Sampling is lossy.** Brief changes between samples, subtle text updates, cursor activity and continuous animation can cause misses or false positives. Presets are starting points, not universal calibration.
- **ASR needs review.** Accents, overlapping voices, unusual names, music and noise can produce errors. No representative heavy-accent benchmark is claimed. Timestamps are estimates; coarse fallback is explicitly labeled.
- **Overview is a preview.** Many frames make individual tiles small. Open a frame for detail or use the full export; no frame is silently removed to make the overview fit.
- **Exports can grow.** Embedded WAV audio prioritizes playback compatibility over size. Base64 adds roughly one third. Evidence/export budgets fail explicitly rather than silently dropping requested assets. Older retained AAC results are converted locally for playback/export; jobs that never retained audio must be rerun to include it.
- **Desktop resource limits apply.** Visual jobs are limited to 4K, four hours, 2,000 retained frames and configured disk budgets. Results persist until deleted. Interrupted work does not resume after a server restart.
- **Platform support is uneven.** Apple silicon inference is verified; non-Apple real-hardware inference and native macOS packaging remain unverified/unimplemented. Current UI and export browser coverage is listed in the validation notes.

## Contributing

New to the codebase? Start with [CONTRIBUTING.md](CONTRIBUTING.md) for setup, the module map, test commands, change boundaries and a first-contribution checklist.

**Public source does not mean open source.** Kiroku remains under its [proprietary evaluation license](LICENSE). You can inspect and evaluate it under that license; modifications and derivative works require prior written permission. Discuss a proposed change with the maintainer and obtain authorization before preparing code changes. Bug reports, reproducible examples and design feedback are useful starting points; use synthetic media rather than private recordings.

## Roadmap

- [ ] Package the shared local core in a native macOS application.
- [ ] Build a consented accent and real-presentation evaluation corpus.
- [ ] Measure memory, cold starts and concurrency across supported hardware.
- [ ] Improve navigation for very large visual records.
- [ ] Explore optional OCR and richer local indexing without making cloud inference a prerequisite.

These are directions, not shipped features or delivery commitments.

## Origin

Kiroku was inspired by a limitation encountered while using ChatGPT. It grew into a standalone way to carry recording evidence into a portable document: original frames, spoken words, timing and playable audio together, rather than a transcript separated from its context.

The name means “record” in Japanese. The goal is simple: keep enough of the original recording to make the words useful later.
