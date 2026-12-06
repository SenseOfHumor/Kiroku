---
name: Kiroku
colors: {primary: "#535fbd", hover: "#5965c7", brand: "#5e6ad2", focus: "#828fff", canvas: "#010102", surface: "#0f1011", input: "#141516", control: "#18191a", ink: "#f7f8f8", muted: "#a3a8b1", line: "#23252a", border: "#34343a", dash: "#3e3e44", white: "#ffffff", text: "#d0d6e0", selected: "#202124", toast: "#52545a"}
typography:
  size-12: {fontSize: 12px}
  size-13: {fontSize: 13px}
  size-14: {fontSize: 14px}
  size-16: {fontSize: 16px}
  size-17: {fontSize: 17px}
  size-22: {fontSize: 22px}
  size-23: {fontSize: 23px}
  size-24: {fontSize: 24px}
  size-26: {fontSize: 26px}
rounded: {tiny: 4px, input: 6px, control: 8px, panel: 12px, circle: 50%}
components:
  button-primary: {backgroundColor: "{colors.primary}", textColor: "{colors.white}"}
  button-secondary: {backgroundColor: "{colors.control}", textColor: "{colors.ink}"}
  text-input: {backgroundColor: "{colors.input}", textColor: "{colors.ink}"}
---

# Kiroku design system

## Overview

**Creative North Star: "A quiet place for every word"**

Japanese zen restraint, expressed through dark surfaces, quiet spacing and English interface copy. The user-selected A1 listening owl is the brand mark. This documents the shipped interface; it introduces no new visual direction.

**Key Characteristics:** compact workbench, local processing, readable transcripts, restrained lavender.

## Colors

Lavender is reserved for the brand, primary action, selection, progress and focus. Primary buttons use the darker primary fill for white-text contrast. Neutral surfaces define depth through tone and hairlines.

**The Readable Action Rule.** Use on-primary text on the primary fill, never on the brighter focus color.

## Typography

Use the system sans stack for headings, controls and transcript prose. Functional text has a 12px floor. The desktop heading reduces to 24px at shorter viewport heights. Timestamp headings and the Markdown editor use a system monospace stack.

## Layout

The sidebar is 208px wide, or 184px below 1150px. A 310px source column, reduced to 280px below 1150px, leaves remaining width to the transcript. Above 900px, bound the studio to the viewport and scroll long content inside its panel. Below 900px, stack panels and allow page scrolling. Below 600px, the library becomes a compact header. Keep copy, save, download and transcription actions visible on standard desktop screens.

## Elevation & Depth

Use tonal layering and full hairline borders. Settings use an anchored panel. Do not add decorative shadows, atmospheric gradients or glow effects.

## Shapes

Use the documented control, input and panel radii. Preserve the owl asset proportions. Small switches and the empty-state circle are the only rounded silhouettes beyond these controls.

## Components

Primary transcription action; secondary copy/save/download buttons; labeled language and text inputs; native vocabulary disclosure; library navigation; native progress element; editable Markdown and safe DOM-text preview. Show preparation as indeterminate and audio coverage as a percentage. Partial transcripts are read-only until completion. Clipboard failure selects the Markdown for keyboard copying. Respect reduced motion and visible keyboard focus.

## Do's and Don'ts

- Do keep interface copy in English and model progress tied to processed audio.
- Do preserve the user-selected owl; originals and prompts live in docs/logo-candidates.
- Do keep the transcript pane independently scrollable on desktop.
- Don't shrink functional text to make a layout fit.
- Don't use the bright focus color as a white-text button background.
