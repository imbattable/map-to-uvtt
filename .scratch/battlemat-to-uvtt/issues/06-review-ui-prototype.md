# Review and sign-off UI behaviour

Type: prototype
Status: resolved
Blocked by: 01

## Question

How should the GM review, correct, and sign off a draft on a canvas overlay? Build a rough, throwaway UI over a sample battlemat with a fake draft. Use it to settle how each feature category is shown and edited (add, move, delete, and split walls; toggle a portal between door and window; place lights), how the GM confirms pixels-per-grid (including the "set the hex type in your VTT after import" hint for hex maps), how the per-category sign-off checklist works, and when export becomes available. Keep to what UVTT can express ([UVTT format: what walls, portals, and lights can express](01-uvtt-format-capabilities.md)).

## Answer

Use the guided three-step review: Walls, Portals, then Lights. Each category has a canvas overlay with direct manipulation and editable UVTT fields. The GM can add, move, split, and delete wall geometry, with coordinate arrays editable in grid units. Structural walls (`line_of_sight`) and free-standing object outlines (`objects_line_of_sight`) are separate layers under the Walls sign-off; an opt-in checkbox exports both as `line_of_sight` only.

Portal fields are position, both bounds endpoints, rotation, `closed` (door/window), and `freestanding`. Light fields are position, range, intensity, colour, and shadows. Grid confirmation uses pixels-per-grid; the UI presents square UVTT format and reminds hex-map users to set hex type in their VTT after import.

Sign-off is per feature category. Editing a signed category clears its sign-off, and export remains disabled until all three categories are signed off. The user confirmed that all UVTT portal and light attributes should be editable.

## Prototype

[review-ui.html](../prototype/review-ui.html) has three switchable layouts: canvas-first (`?variant=A`), review queue (`?variant=B`), and guided sign-off (`?variant=C`). The captured source is on the `prototype/review-signoff-ui` branch; switch to that branch to open the final prototype. Use the bottom switcher or left/right arrow keys.
