---
version: 1
slug: "kiroku-web-visual-js"
primary_target: "kiroku/web/visual.js"
related_targets: ["kiroku/web/index.html","kiroku/web/style.css"]
---

# Visual Transcription

Mode: Operate. Audience: people reviewing local lectures, narrated slides and screen recordings.
Scope: kiroku/web/index.html, visual.js and visual styles. Extend the existing studio without changing its global design system or audio editor.

THESIS: Original visual evidence and spoken words share one honest timeline.
OWN-WORLD: Inherit Kiroku's dark ink surfaces, restrained lavender, English typography, owl and ensō empty-state geometry.
STORY: Select and inspect a video, tune a preset, process with independent progress, search the evidence, export a portable record or delete it.
FIRST VIEWPORT: Existing sidebar gains a separate Visual Transcription button; compact source controls left, wider searchable evidence pane right. Main actions and exports stay inside the laptop viewport; long settings and records scroll internally. Mobile stacks the same controls without horizontal overflow.
FORM: seed: none (pinned). User specification: “Use the existing platform design system and navigation” and “Preserve the existing Audio Transcription tool and introduce Visual Transcription as a separate tool in the existing navigation.”
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

States: validation, queued, running, independent visual/audio progress, synchronization, ready, partial, failed, cancelling and cancelled. Exports have explicit retained-audio choice and size guidance. Native controls, accessible labels, keyboard focus, text-only DOM rendering, original frame assets; no new illustrative rasters. The global DESIGN.md tokens remain authoritative.

Review: All six idle/ready captures were reviewed at 1366×768, 1280×720 and 390×844. The reviewer identified one overlapping-probe race; disabling selection during inspection and rejecting concurrent drops resolved it. The verdict pass scored that finding resolved and ship at its scope. DESIGN.md and the incumbent token system were preserved.
