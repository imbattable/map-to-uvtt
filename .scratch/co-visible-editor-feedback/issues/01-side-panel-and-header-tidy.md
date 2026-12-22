# 01: Side panel and header tidy

Spec: [Co-visible editor feedback](../spec.md) (#2, #3, #8 in [notes.md](../notes.md))

**What to build:** Three layout fixes in the side panel and header.

- **Side panel:** the side panel is always shown once a draft exists, and the "Hide panel" button goes. Inventory groups stay collapsible.
- **Grid in the panel:** after the first grid confirmation, the grid controls live in the side panel instead of an overlay on the canvas. They're the detected size, runner-ups, "Other" (whole pixels per grid), and the not-tiling warning. They sit in a "Grid and scale" section that takes over "Feet per square and ambient". Changing the size there behaves like today's "Change grid": a confirm that the draft, edits and sign-offs are discarded, then re-detection with the kept wall strategy, as one undo step. The header's "Change grid" button goes. The first confirmation, before any draft exists, works as it does now.
- **Coordinate readout:** the readout moves to the far right of the header, in a fixed-width slot that's always reserved, and shows "–" when the cursor is off the canvas. The header buttons never move.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] No "Hide panel" button. The side panel is always shown with a draft, and inventory groups still collapse
- [x] The grid overlay doesn't reappear after the first confirmation, and the header has no "Change grid" button
- [x] A "Grid and scale" section in the side panel holds the detected size, runner-ups, "Other", the not-tiling warning, feet per square, and ambient
- [x] Picking or typing a size there asks for confirmation, then re-detects with the kept wall strategy as one undo step. Cancelling changes nothing
- [x] The not-tiling warning shows in the panel for a size that doesn't tile
- [x] The coordinate readout is the last item in the header and shows "–" off the canvas. The header buttons keep their positions as the cursor enters and leaves the canvas
- [x] Browser e2e tests cover each of the above

## Comments

**2026-11-26:** Implemented in `46f0c80`; `3b26f34` covers clicking a preset after typing, clearing all three sign-offs, and keeping the readout visible at 800 px.
