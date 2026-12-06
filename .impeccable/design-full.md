---
name: Kiroku
description: A friendly local studio for recordings and useful records.
colors: {primary: "#1868db", hover: "#1254b5", canvas: "#ffffff", soft: "#f0f1f2", blue-soft: "#e9f2fe", ink: "#292a2e", muted: "#60646c", line: "#e4e2e7", danger: "#a32b36", selection: "#c5dcfa", drop-border: "#a5c4ee", drop-hover: "#dceafd", inactive: "#bcc2cb"}
typography:
  body: {fontFamily: '"Plus Jakarta Sans", sans-serif', fontSize: 14px, lineHeight: 1.5}
  headline: {fontSize: 32px, fontWeight: 700, lineHeight: 1.2, letterSpacing: -0.03em}
  label: {fontSize: 12px, fontWeight: 600}
rounded: {input: 12px, nav: 14px, inset: 18px, panel: 24px, pill: 9999px}
spacing: {small: 8px, medium: 16px, large: 24px}
components:
  button-primary: {backgroundColor: "{colors.primary}", textColor: "{colors.canvas}", rounded: "{rounded.pill}", padding: 8px 16px}
  button-primary-hover: {backgroundColor: "{colors.hover}"}
---
# Design System: Kiroku

## Overview
**Creative North Star: "The Friendly Local Studio"**

Kiroku is a friendly local studio: crisp white paper, confident cobalt actions and soft rounded containers. Its Loom-inspired warmth supports a compact working interface, with recording controls and review content clearly separated. Simplicity means showing essential decisions first and exposing fine controls through Basic/Advanced disclosure.

**Key Characteristics:**
- White paper, cobalt actions and readable neutral text.
- Compact operation with progressive disclosure.
- Soft panels, pill controls and original evidence.

The user's replacement brief is preserved intact, with its attribution and license, in [docs/design-loom-reference.md](../docs/design-loom-reference.md). Adapt its visual principles to a local working studio. The authoritative surface contract is [surfaces/kiroku-web-index-html.md](surfaces/kiroku-web-index-html.md).

## Colors
### Primary
Cobalt marks actions, navigation selection, links and focus. Hover deepens the same accent. Blue soft provides an upload target, status pill and empty-state field.
### Neutral
White is the canvas and panel surface; soft grey grounds the sidebar and segmented controls. Ink carries content, readable muted grey carries supporting copy, and the pale line separates surfaces. Danger marks errors and deletion. Selection is the text-highlight wash; drop-border outlines upload targets; drop-hover deepens them on interaction; inactive marks unchecked switch tracks and scrollbar thumbs.

**The One Accent Rule.** Cobalt communicates action and state; the owl's retained artwork is an identity asset, not a second interface accent.

## Typography
Use self-hosted Plus Jakarta Sans (sans-serif fallback), supplied in Latin and Latin Extended WOFF2 with OFL.txt. The supplied Loom brief explicitly recommends Plus Jakarta Sans as a substitute for Charlie; this brief-driven choice is retained. No proprietary Charlie fonts. Body is compact (14px/1.5). Headings are bold with tight tracking; the main heading reduces from 32px to 28px on compact-height desktops and phones. Panel headings are 15px/700; labels and support text are 12–13px. Markdown content uses 14px/1.8 with paragraphs capped at 75ch; source editing uses 13px/1.8 ui-monospace. Maintain English interface copy.

## Layout
A fixed 220px sidebar accompanies a viewport-height workspace. A 300px source column and flexible review column use a 24px gap. At 1150px the sidebar becomes 184px, source 270px and gap 16px. At 900px panels stack and the page scrolls. At 600px navigation becomes a top header; populated audio libraries remain reachable as a horizontal list. Compact-height desktop rules reduce padding and heading size to preserve action and export visibility.

Source options scroll internally on desktop. Audio review scrolls independently. The visual atlas never scrolls: a 16:9 all-frame board is capped at 440px and dynamically shrinks to available review space. A selected text excerpt stays compact; a modal loads original frame and full text on demand. Mobile retains every control in a vertical flow.

## Elevation & Depth
Panels use borders and soft tonal layering, without card shadows. The settings overlay alone uses `0 16px 48px #292a2e24`. Native modal backdrop is `#292a2e66`. Switch-thumb motion is a short 0.15s ease-out transition; reduced-motion preferences disable transitions and animation.

## Shapes
Panels and dialogs use 24px corners. Inputs use 12px; navigation and toast 14px; inset upload and empty states 18px. Primary and secondary actions, status badges and segmented controls use full pills. Borders are 1px; the upload boundary is dashed. Keep the owl's established shape and existing size-only derivatives.

## Components
### Buttons
Primary actions use white text on cobalt, deepen on hover, and use 13px/600 type, 8px 16px padding and a 38px minimum height. Source actions reach 40px; mobile primary and secondary controls reach 44px. Secondary actions use white with a pale border and soft-grey hover. Text actions use cobalt and a blue-soft hover. Disabled controls use soft grey and muted text. All controls have a 3px cobalt focus outline with a 3px offset.
### Inputs / Fields
White fields have a pale 1px border, 12px corners and 9px 12px padding. Labels remain visible. The visual search field uses soft grey. Native selects retain familiar keyboard behavior.
### Navigation
Audio and Visual remain separate tools. Inactive navigation uses muted text; active navigation uses cobalt on white, with a blue-soft hover. Its 44px minimum height persists across layouts. Returning to Audio preserves current work.
### Chips / Status
The local-model badge uses cobalt on blue soft, pill corners and 12px/600 type. Status messages remain readable text rather than color alone.
### Cards / Containers
Source and review panels share white surfaces, pale borders and 24px corners. Desktop source padding is 20px, reduced to 16px on compact-height screens. Review headers and footers stay separate from scrolling content.
### Basic / Advanced
The pill segment uses soft-grey backing and a white selected button with dark text. Native buttons expose `aria-pressed`; fine controls are hidden until Advanced is selected, with values retained.
### All-frame overview
A bounded atlas shows every frame; cobalt outlines the selected tile. Time labels hide for dense contact sheets. Search highlights matching evidence, while explicit full-frame and transcript actions open complete detail. Retained audio supplies native playback and a visible export choice; exports retain full original evidence. Frame selection makes a concise polite live announcement. Visual deletion requires confirmation and clears playback resources.

## Do's and Don'ts
### Do:
- Do use cobalt for primary actions, links, selection and visible keyboard focus.
- Do start with Basic controls and preserve values when switching modes.
- Do keep every frame represented in a bounded overview and offer full detail explicitly.
- Do retain the selected listening owl A1 and self-hosted font assets.
### Don't:
- Don't restore the superseded dark lavender theme.
- Don't import proprietary Charlie fonts or remote font dependencies.
- Don't turn the working studio into an oversized marketing page.
- Don't confuse a compact preview with complete exported evidence.
