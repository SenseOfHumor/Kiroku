# Kiroku
<!-- impeccable:product-schema 1 -->

## Platform
web

## Stack
FastAPI with a dependency-free browser frontend; local MLX inference on Apple silicon and faster-whisper elsewhere. Modular Python core supports a future native macOS host.

## Product Purpose
A standalone local studio that accepts recordings and produces useful, reviewable records. Audio transcription produces editable Markdown; visual transcription connects original frames with spoken words. English with heavy accents is a priority; accuracy requires human review and no accent-specific benchmark is claimed.

## Capabilities and Constraints
Local model discovery and explicit model download; local inference with no cloud processing calls. Initial model downloads require network access. Bounded jobs, progress, incremental audio preview, language and vocabulary controls, optional timestamps, editable Markdown, safe preview, clipboard copy, manual download, local autosave and a saved audio library remain supported.

Visual transcription uses SSIM frame selection and word alignment. A bounded all-frame atlas previews the complete recording without a scrolling frame document; selection exposes an excerpt, playback and an on-demand original-frame/full-transcript dialog. Search and portable exports retain the underlying evidence. Optional retained PCM WAV supports playback and audio-inclusive exports. Temporary source uploads are removed after processing; saved records and retained evidence persist until deleted.

Basic/Advanced modes separate essential choices from fine controls without discarding selected values. The isolated model-owning process exits after five idle minutes with no queued or active transcription; browser and server resources remain necessary while the app stays open. No fabricated summaries or speaker identification.

## Brand Commitments
The user's Loom-inspired redesign supersedes the prior dark theme: simplicity, crisp white paper, cobalt actions, soft rounded panels and compact operation. The attributed source is docs/design-loom-reference.md; actual implementation tokens live in DESIGN.md and full guidance in .impeccable/design-full.md. Interface copy is English. Use self-hosted Plus Jakarta Sans with its OFL license, not proprietary Charlie fonts.

Retain the user-selected A1 listening owl and existing production derivatives. No new generated art is required. Private recordings, honest original evidence and explicit local processing remain durable product commitments.
