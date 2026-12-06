# Visual Transcription

Kiroku turns a local video into original representative frames and time-aligned spoken text. It uses deterministic image comparison and the existing Whisper engine. No vision model, OCR, cloud API, generated summary, or new database is involved.

## Implementation plan and integration points

1. Preserve `Jobs.pool` and its four shared queue slots as the resource gate. Visual jobs use this same pool and `InferenceRuntime`; audio jobs remain on their original route.
2. Add `visual/media.py` for FFprobe validation, stream selection and a shared microsecond timeline; `visual/detect.py` for incremental decoding and SSIM state transitions.
3. Retain native words in `engines/whisper.py`. Join them to visual intervals in `visual/document.py`, validate a versioned manifest, and preserve unmatched speech and raw adapter output.
4. Run visual decoding and the existing ASR adapter concurrently in `visual/jobs.py`, with independent progress and cancellation. Offer sequential execution for resource contention.
5. Build exports from that manifest in `visual/export.py`. Add local API routes and an English tool in the existing workbench, without replacing the audio editor or user settings.
6. Verify deterministic fixtures, installed-model browser integration, offline exports, accessibility/layout, and existing quality/security checks before committing.

## Use it

Install the existing requirements (`uv sync --locked`, FFmpeg including FFprobe), start `uv run --no-dev python -m kiroku`, and open [the visual studio](http://127.0.0.1:8765/#visual).

1. Choose **Visual Transcription**, then drop a video. Kiroku probes the container rather than trusting its extension. Metadata lists duration, resolution and audio tracks.
2. Select the audio track, language and detection preset. Select **Advanced** to adjust thresholds or retain original audio. Retained playback audio is mono 16 kHz PCM16 WAV from the original selected track, not synthesized speech. WAV is also embedded in offline HTML. Older retained AAC jobs get a locally cached WAV compatibility copy; their original asset is preserved. Offline playback and timestamp seeking are checked in Chromium and WebKit.
3. Select **Create visual transcript**. Visual and audio progress reflect processed timestamps, not timers. Whisper text appears as windows finish. Final visual grouping appears after both workers finish.
4. Search spoken words and inspect the bounded all-frame overview. Select a frame for an excerpt; open its full original frame and transcript on demand. The overview does not scroll or omit frames. Original audio is retained by default in the UI, and interval playback is available. **Cancel processing** propagates to both workers; an in-flight inference window can take time to finish. The status stays *cancelling* until cleanup completes.
5. Download **HTML**, **Markdown ZIP** (`report.md`, manifest and frames), or **JSON ZIP** (manifest and frames). Audio inclusion defaults on when audio exists; turn it off explicitly if desired. HTML works offline, including text search, timestamp navigation and retained audio. It remains readable with JavaScript disabled.

Visual results save locally in `KIROKU_DATA_DIR/visual/<job-id>/`. Use **Saved visual transcripts** to reopen them, including after server restart; **Delete** removes a result and its exports. Unlike the audio tool's optional autosave, visual evidence persists by default because its manifest depends on frame assets. Original uploads and intermediate WAVs are deleted after processing. Do not keep sensitive results longer than needed.

## Presets and detection

| Preset | Samples/sec | SSIM distance threshold | Stability | Periodic snapshot |
| --- | ---: | ---: | ---: | ---: |
| Presentation | 2 | 0.18 | 0.5 s | 60 s |
| Screen recording | 4 | 0.15 | 0.5 s | 30 s |
| High motion | 5 | 0.25 | 0.4 s | 10 s |

These are starting points, not universally calibrated thresholds. All presets default to a 0.5-second minimum interval. A higher threshold generally reduces retained images. Disable periodic snapshots with `0`.

The detector computes local-window SSIM (7-pixel uniform window, explicit 8-bit range), clamps `1 - SSIM` to `[0,1]`, and compares both adjacent samples and the last retained reference. A 4×4 regional comparison retains persistent local updates when at least one region exceeds the threshold; a normalized RGB mean absolute difference also detects color-only changes. There is no opaque weighted score. Cursor-scale changes are suppressed by regional area, persistence and debounce; an important small change can still be missed, or animation can cause false positives.

A candidate records its onset separately from its settled representative image. Returning to the reference discards a transient candidate. A confirmed change closes the previous interval at the onset. Continuous motion has a bounded confirmation timeout (at least 3 seconds or four stability windows) and is labeled **motion fallback**. A pending final short scene retains its latest image as a fallback rather than being silently dropped. Periodic snapshots are explicitly labeled. Revisiting a slide creates a new timeline event.

Analysis is reduced to a 640-pixel long edge; exported images retain the selected decoded frame's native resolution and orientation. Image quality is configurable WebP quality 60–100, default 92. FFmpeg applies normal display rotation. No generative captions or semantic scene interpretation are provided.

## Timeline and schema

[JSON Schema](visual-transcript.schema.json) documents version `1.0`. The canonical document includes source stream indexes, offsets and time base; detector settings/version; ASR status/model; processing warnings/diagnostics; visual intervals; words; original ASR segment records; unmatched speech; assets and raw adapter output. Asset paths are relative, job-scoped and validated; portable exports contain no source filesystem paths.

All canonical times use integer **microseconds**. FFmpeg `select` preserves source PTS (including VFR); frame indexes divided by assumed FPS are never used. Both streams normalize against the container's start timestamp. ASR times receive the selected audio track's offset; audio extraction does not trim leading silence. The faster-whisper VAD wrapper restores source-relative timestamps. Native timing is still an estimate, especially with malformed metadata, edit lists and unusual codecs.

Intervals are half-open `[start_us, end_us)`. Each word belongs to the interval containing its midpoint; an exact tie goes to the next interval. Its original boundaries remain intact. Speech at the final endpoint or outside visual coverage is unmatched, never discarded. When native words are unavailable, a whole ASR segment goes to the interval with maximum overlap; ties select the earliest interval. Mixed output is labeled. Coarse segments are never split into invented word timings. Native token spacing and punctuation are preserved; raw ASR remains separate from grouped text.

When video stream duration is missing, Kiroku uses a native stream end tag when available, normalized against the shared origin (including nonzero-start Matroska). Otherwise container end is a labeled estimate. If neither end is available, `end_us` is `null`; `coverage_end_us` is the last observed sampled timestamp plus one microsecond (the representable tick), and later speech remains unmatched. Sparse input timestamps and sampling can conceal brief events or gaps. No claim is made that every visual change or actual coverage gap is recovered.

## Concurrency, limits and privacy

One job runs in the shared resource pool at a time; up to four audio/visual jobs can be active or queued. Within a visual job there are two workers: CPU decoding/detection and the existing ASR process. Whisper is not instantiated twice. **Process sequentially** runs them in order when memory or thermal contention makes concurrency undesirable. No automatic low-memory detection or speedup guarantee is claimed.

Decoding uses a pipe with backpressure and keeps one current frame, a reference and one candidate image. It does not retain a gallery of decoded frames in RAM. FFmpeg thread counts are bounded. Limits are 4K input, 32 streams, four hours of source timeline, two hours per decoding operation, 2,000 retained frames, and a configurable evidence budget (512 MiB by default). Upload size remains the existing `KIROKU_MAX_UPLOAD_MB` limit. Completed results persist until deleted; total library disk usage is not automatically evicted.

Configure budgets before starting:

```sh
KIROKU_VISUAL_ASSETS_MB=512 KIROKU_VISUAL_EXPORT_MB=768 uv run --no-dev python -m kiroku
```

Evidence budget is bounded to 16–2,048 MiB and export budget to 16–4,096 MiB. Exceeding a limit fails explicitly; Kiroku does not silently omit frames. Export sizes are estimated before writing; HTML base64 adds roughly one third to binary asset size. Images/audio are encoded into HTML incrementally, ZIP assets stream from disk, writes are atomic, and failed writes are removed. The export audio option is disabled when audio was not retained.

All inference and media analysis run locally. First-time model/dependency downloads still need the existing explicit setup. No new network service or telemetry is added. Media paths never pass through a shell. Existing loopback Host/Origin restrictions remain, and result routes validate job UUIDs. HTML escapes content, has a restrictive CSP and a hash-authorized fixed script; Markdown escapes transcript syntax. Exports are serialized independently of job progress updates.

The five-minute idle model-release policy also considers queued/running visual jobs. Cancelling releases the inference owner through the existing runtime error path, and the next job can reload it. Decoder subprocesses terminate and abandoned media/frame directories are removed. Finished jobs are capped at 100 in-memory entries; saved manifests remain on disk.

## Failure and recovery

- **No audio:** valid visual-only result, explicitly marked absent. No model is needed.
- **ASR failed / model missing:** labeled visual-only partial result and the audio-worker error. Open Model & storage settings, download the model, and retry the original file.
- **Visual failed:** retain a labeled audio-only partial result with all speech in the unmatched bucket when ASR succeeded.
- **Corrupt file / no video:** actionable failure; audio-only files should use Audio Transcription.
- **Cancelled:** intermediate data is removed; choose the file again or reuse the still-selected browser file to retry. Completed results survive restart; in-progress jobs do not resume after server shutdown/crash.
- **Missed slide / excessive frames:** increase sampling or reduce/increase the threshold respectively. Persistent UI animation may need a longer stability window or the high-motion preset. These controls cannot recover events never sampled.

## Verification and measured example

Run `uv run pytest -q`, `uv run ruff check kiroku scripts security tests`, and `uv run ruff format --check kiroku scripts security tests`. Deterministic tests generate tiny FFmpeg fixtures without downloading a model. `uv run python scripts/visual_check.py` is an optional installed-model/browser integration check, using the existing synthetic `artifacts/smoke.mp4` fixture documented in `validation.md`.

On the local Apple silicon Mac (24 GB unified memory, MLX large-v3), the initial integration run used a 320×240 static video, 9-second video stream and 9.925351-second total media duration. The 2 fps setting retained 1 frame from 9 available samples (88.9% reduction relative to samples), and preserved 22 ASR words including speech outside video coverage. Visual work took 0.212 s, audio plus optional encoding 3.731 s, and wall time 3.754 s. Model residency affects this result. Export sizes with audio were 142,428-byte HTML, 107,914-byte Markdown ZIP and 107,569-byte JSON ZIP before adding offline search/provenance controls. These are fixture measurements, not throughput or quality promises; see the latest local integration artifact for current sizes.

Synthetic ground truth: a 4-second, 160×120 two-slide video yields eight samples at 2 fps and two visual intervals, with the slide boundary at exactly 2.0 s (zero boundary error, zero missed/extra transitions on this fixture). Tests also cover cursor noise, transient animation, persistent regions, slow accumulated change, continuous motion, repeated slides, short final scenes, VFR, nonzero PTS, audio offsets, unknown duration, coarse and word alignment, cancellation, partial failures and portable exports. Actual total decoded-frame count and peak RAM/GPU usage were not instrumented. No real private presentation was used or universal retention rate claimed. Cross-platform non-Apple inference still requires hardware validation.


A second installed-model run used a clearly labeled 1280×720 synthetic lecture: 10 seconds, two slides, 20 samples, two retained frames (90% reduction from samples), and a detected transition at precisely 5.0 seconds. Visual processing took 0.631 s, audio 3.185 s and wall time 3.206 s. The sentence spanning the slide boundary was divided by native word midpoints, with no duplication. These measurements do not establish a speedup over sequential execution. Current offline exports from the smaller fixture passed browser search and audio checks; the final fixture artifacts remain local under ignored `artifacts/`.

Direct dependencies added are NumPy (safe pixel arithmetic), SciPy (bounded local SSIM filters), Pillow (native image decoding/encoding) and typing-extensions (validated typed contracts). NumPy, SciPy and typing-extensions were already present transitively; Pillow is the additional image codec dependency. No OpenCV or second inference backend was introduced.

Final local checks: 40 tests passed, Ruff lint and formatting passed, the installed-model audio browser regression passed, and the visual browser check passed including the overlapping-probe regression. Existing layout/copy checks passed five desktop sizes and mobile. Impeccable reviewed six idle/ready captures and scored its one requested fix resolved. Local Semgrep found zero findings; Trivy found zero dependency vulnerabilities; OSS inventory covered 70 packages with zero metadata errors. GitHub Actions repeats the security scans for the final commit.


## Loom-inspired workbench and export follow-up

The current UI follows the supplied Loom analysis: white surfaces, cobalt actions, rounded controls and bundled Plus Jakarta Sans. Basic/Advanced modes preserve tuning values. The preview uses a single bounded 1280×720 contact sheet even with 2,000 frames, with keyboard selection and an on-demand full-frame/transcript dialog. Exports continue to contain original full-resolution assets; preview downsampling does not alter evidence. The UI prepares exports through a small JSON request, then lets the browser stream the prepared file rather than buffering a potentially large file in JavaScript.

Use `uv run playwright install chromium webkit` and `uv run python scripts/offline_check.py` to verify the committed sample's images, embedded WAV playback, timestamp seeking, search and absence of external requests. The benchmark in the README is a newer warm-model run; previous measurements above remain historical evidence.
