# Kiroku design

Based on the user-supplied Linear design guide, preserved in docs/frontend-reference.md.

Near-black #010102 canvas; #0f1011, #141516, #18191a surface hierarchy; #23252a hairlines; #f7f8f8 foreground; #a3a8b1 supporting text. Lavender #5e6ad2 is reserved for the brand, primary action, focus and links. System sans follows the source's permitted SF Pro fallback; All interface copy is English, including the expressive “Keep your words.” title. Japanese zen influence remains in restraint and spacing. Controls have 8px radii; enclosing panels 12px. No remotely loaded fonts, decorative gradients, or cloud dependencies.

## Direction contract
THESIS: A quiet transcription workbench, built around listening and keeping words.
OWN-WORLD: Dark ink surfaces, restrained lavender, English expressive typography and a spare ensō geometry in the empty transcript.
STORY: Bring a recording, adjust language and vocabulary, transcribe locally, review and keep Markdown.
FIRST VIEWPORT: Narrow library sidebar; compact single-line introduction; source controls left, larger transcript editor right within the desktop viewport. Controls and document remain distinct at every width.
FORM: seed: none (pinned). User: “Japanese zen design” and “follow this design doc for the frontend look”.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.

## Responsive behavior
Two work panels collapse to one at 900px. The library becomes a compact header and horizontal list below 600px. Reduced motion is respected. Controls use visible focus, semantic labels and status announcements. Preview uses DOM text nodes, never unsanitized HTML.

## Live transcription
Audio processing has a native progress element, percentage, and processed/total duration. Preparing and uploading are indeterminate. Preview updates in batches; editing is locked until completion, but partial Markdown can be downloaded. Mobile keeps progress next to the source controls and collapses the expressive side title.

## Compact workspace and brand update

The desktop layout is bounded by the viewport; the source panel keeps the primary action and progress visible, and the transcript body scrolls independently. The introduction uses a 24–26px heading. Names/vocabulary uses native details disclosure; language, timestamps and autosave stay directly accessible. Functional text is at least 12px. Primary CTA fill is a slightly darker lavender (#535fbd, hover #5965c7) to preserve white-text contrast. The 310px source column gives remaining width to the transcript. Mobile stacks panels and allows page scrolling rather than clipping content.

Copy transcript uses the Clipboard API with immediate feedback; blocked permission selects the Markdown for keyboard copying. The user selected logo A1, a listening owl, generated using ip-as-logo. All six original raster candidates and exact prompts are preserved in docs/logo-candidates. Production icons are size-only derivatives of A1.
