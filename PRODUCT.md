# Kiroku
<!-- impeccable:product-schema 1 -->

## Platform
web

## Stack
Delegated by the user. FastAPI, a dependency-free browser frontend, MLX on Apple silicon, faster-whisper elsewhere. Modular Python core for a future native macOS host.

## Product Purpose
A standalone local transcription application accepting audio and video and producing clean, structured Markdown. English with heavy accents is a priority. Accuracy requires human review; no accent-specific benchmark is claimed.

## Capabilities and Constraints
Local model discovery, prompted model download, local GPU inference on Apple silicon, bounded job queue, optional timestamp headings, vocabulary hints, incremental live preview, duration-based transcription progress, editable Markdown, safe preview, clipboard copy, manual download, compact desktop layout, five-minute idle model-process release, local autosave toggle and saved library. No fabricated summaries or speaker identification. Uploaded media is temporary and removed after processing. Autosaved transcripts persist until deleted.

## Brand Commitments
Kiroku, Japanese zen design with English-only interface copy (updated user preference), and /Users/dream/Documents/frontend.md as the frontend visual authority.

The user selected logo candidate A1, a listening owl. Model allocations are owned by an isolated process, which exits after five idle minutes with no queued or active transcription; browser and server resources remain necessary to keep the app open.
