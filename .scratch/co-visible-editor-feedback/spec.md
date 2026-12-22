# Spec: Co-visible editor feedback

Status: resolved

Source: [notes.md](./notes.md), the GM's feedback from the first use of the co-visible editor built in [import-check-feedback](../import-check-feedback/spec.md), sharpened in a grilling session. Vocabulary follows [GLOSSARY.md](../../GLOSSARY.md). Builds on [ADR 0002: one co-visible editor](../../docs/adr/0002-one-co-visible-editor.md). Note numbers below (`#n`) refer to the items in notes.md.

## Problem Statement

The co-visible editor works, and the Floor boundary inset fixed fog leaking into rooms (#1). Using it on the five core maps showed some remaining friction. The "Hide panel" button collapses the side panel's contents but leaves the empty panel box on the canvas, so it achieves nothing (#2). After the grid is confirmed, the grid controls still live in an overlay on the canvas, reached through a "Change grid" header button, which clutters the canvas (#3). A portal whose ends rest on the end points of walls comes apart from them when one end is dragged, leaving a gap (#4). There's no way to draw an object outline, and only an outline can be switched, through a toolbar button that appears only for outlines. A structural wall can't be turned into an outline (#6). The cursor coordinate readout sits between the status text and the Undo button. It appears and disappears as the cursor enters and leaves the canvas, so the header buttons jump (#8).

## Solution

Five editor changes. The side panel is always shown, and the "Hide panel" button goes. Once the grid is confirmed, its controls move into the side panel and the "Change grid" button goes. A portal end resting on a wall's end point is glued to it, so dragging the portal end drags the wall point too, with Alt to let go. Selecting a wall or an outline opens a popup that switches it between structural wall and object outline, which also makes outlines drawable: draw a wall, then switch it. The coordinate readout gets a fixed slot at the far right of the header.

## User Stories

### Side panel

1. As a GM, I want the side panel always shown, without a "Hide panel" button that leaves an empty box behind, so that the editor has no control that does nothing.
2. As a GM, I want the inventory groups to stay collapsible, so that I can still fold away what I'm not working on.

### Grid in the side panel

3. As a GM, I want the grid step before the first confirmation to work as it does now, so that starting a new battlemat doesn't change.
4. As a GM, I want the grid controls in the side panel once the grid is confirmed, so that the canvas has no grid overlay or extra header button.
5. As a GM, I want them under a "Grid and scale" section with feet per square and ambient, so that the map's scale settings are in one place.
6. As a GM, I want the detected size, runner-ups, "Other" field and not-tiling warning there, so that I have the same choices as in the grid step.
7. As a GM, I want changing the size there to behave as "Change grid" does today, so that I'm warned that the draft, edits and sign-offs are discarded, and detection runs again with the current wall strategy.

### Glued portal ends

8. As a GM, I want a portal end that rests on a wall's end point to stay joined to it when I drag it, so that doorways don't open gaps.
9. As a GM, I want dragging a glued portal end to move the wall end point with it, so that the wall follows the portal.
10. As a GM, I want every wall end point at that spot to follow, so that walls meeting there stay joined to each other too.
11. As a GM, I want holding Alt to let go of the wall while dragging, so that I can still pull a portal end free.
12. As a GM, I want one glued drag to undo in one step, so that the wall and portal can't drift out of sync.
13. As a GM, I want a glued drag to withdraw the walls and portals sign-offs, so that I re-check what changed.

### Wall popup

14. As a GM, I want a popup next to a selected structural wall or object outline, so that I edit it where I'm looking, as with lights and portals.
15. As a GM, I want the popup to switch the line between Structural and Object outline, so that I can turn either kind into the other.
16. As a GM, I want to draw an object outline by drawing a wall and switching it, so that I don't need a separate tool.
17. As a GM, I want the popup to show the line's point count, so that I know what I selected.
18. As a GM, I want Delete and close (×/Esc) in the popup, so that it works like the other popups.
19. As a GM, I want each switch to undo in one step and withdraw the walls sign-off, so that switching is safe and the export gating holds.
20. As a GM, I want the toolbar's "Make structural" button gone, so that there's one way to switch a line.

### Coordinate readout

21. As a GM, I want the coordinate readout at the far right of the header, in a fixed-width slot, so that the header buttons never move.
22. As a GM, I want the readout to show "–" when the cursor is off the canvas, instead of disappearing, so that the slot stays put.

## Implementation Decisions

- **Side panel.** Remove the `#review-toggle` button and its collapse behaviour. The panel is always shown once a draft exists. Inventory groups keep their own collapse buttons.
- **Grid and scale section.** The first grid confirmation keeps today's overlay (`#grid-step`). Once the grid is confirmed, the overlay never reappears. Its controls appear in the side panel under "Grid and scale", which takes over the "Feet per square and ambient" section. Those controls are the detected size and runner-ups, "Other" (whole pixels per grid), and the not-tiling warning. Changing the size there goes through today's "Change grid" path: a confirm that the draft, edits and sign-offs are discarded, then re-detection with the kept wall strategy, as one undo step. The header's "Change grid" button is removed. Whether the panel reuses the overlay's controls or a second set built by `grid_step.js` is up to the implementer.
- **Glued portal ends.** A portal end is glued when it lies on a wall's end point (an open wall's first or last point), within the existing on-wall tolerance. Dragging a glued end moves every wall end point at that spot along with it. This applies to structural walls and object outlines alike. Alt while dragging lets go: the end moves alone, as today. Ends on the middle of a wall keep today's behaviour (sliding along a hosted wall, or moving freely). The drag is one history snapshot and withdraws the walls and portals sign-offs. Snapping applies to the dragged end as today, and the glued wall points follow the snapped position.
- **Wall popup.** Selecting a structural wall or object outline (its line, not a single point) opens the popup beside it, placed like the portal popup. It holds a Structural / Object outline segmented switch, the point count, Delete, and ×/Esc. A switch moves the line between the structural and outline layers, records one snapshot, and withdraws the walls sign-off. Portals on a wall switched to an outline become freestanding by the existing on-a-wall rule, because only structural walls host portals. Remove the toolbar's `#tool-promote` ("Make structural") button. No new draw tool.
- **Coordinate readout.** `#cursor-readout` moves to the last position in the header, with a fixed width (monospace, sized for the longest expected text) that's always reserved. Off the canvas it shows "–".
- **Out of the editor:** #5 and #7 are detection problems. They're recorded in the [detection-quality notes](../detection-quality/notes.md) and tracked in [detection-quality ticket 02](../detection-quality/issues/02-wall-sections-detected-as-outlines.md).

## Testing Decisions

- Tests check external behaviour only, what the GM sees and gets from the page, never internal state shapes.
- **Browser e2e (Playwright), the main seam**, extending `tests\test_e2e.py`:
  - no "Hide panel" button
  - grid controls in the side panel after confirmation, and a typed size there re-detecting after the confirm
  - a glued portal end dragging the wall end point, Alt letting go, and one undo restoring both
  - the wall popup switching a structural wall to an outline and back, as one undo step, withdrawing the walls sign-off, with "Make structural" gone
  - the readout slot staying in place, showing "–" off the canvas, with the header buttons keeping their position

  Prior art: the existing e2e suite, including the ticket 07–10 tests for popups, portal drags and sign-off.
- Pure helpers (for example, finding the wall end points glued to a portal end) may get focused unit tests where the repo already tests JS helpers that way. Otherwise e2e covers them.

## Out of Scope

- Detection quality, including the dents next to portals (#5) and wall sections detected as outlines (#7). See [detection-quality](../detection-quality/notes.md).
- A separate draw-outline tool.
- Changing the grid without discarding the draft.
- Gluing portal ends to the middle of walls, beyond today's hosted-wall sliding.

## Further Notes

- Mapping of notes to this spec: #1 → no action (works); #2 → side panel; #3 → grid and scale section; #4 → glued portal ends; #5, #7 → detection-quality; #6 → wall popup; #8 → coordinate readout.
- The ticket 11 re-check (broken walls) is resolved. Its finding that the gaps are detection errors is in detection-quality ticket 02.

## Comments

**2026-11-26:** All three [tickets](./issues/) resolved on `co-visible-editor-feedback`. Full repository checks passed at `3b26f34` (169 tests).
