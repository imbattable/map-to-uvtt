# Detection run and re-detect flow

Type: grilling
Status: resolved
Blocked by: 05, 06

## Question

What happens, step by step, from loading a battlemat to the first draft, and when the GM asks for a re-detect? [Detection approach bake-off](05-detection-bake-off.md) settled three things:

- the GM always confirms the grid before the other detectors run, because grid detection is wrong on painted gridless maps and its confidence doesn't flag it;
- the GM can switch wall strategy (floor boundary vs. paired edges) and re-detect walls;
- detection takes seconds.

Decide:

- how the detected grid size and its runner-up candidates are presented for confirmation;
- what a grid change after review has started does to the draft, the GM's edits, and the sign-offs;
- what re-detecting walls does to wall edits and the Walls sign-off, and whether portals (which depend on walls) are re-detected too;
- what the wall strategies are called in front of the GM.

Fit this into the guided review from [Review and sign-off UI behaviour](06-review-ui-prototype.md). [Wall clean-up rules](11-wall-clean-up-rules.md) never rewrites GM-drawn walls, and it cuts walls at portals as its last step. So decide how a wall re-detect treats GM-edited walls, object outlines, and existing portals.

## Answer

**Flow:** load battlemat → grid detection → mandatory **grid confirmation** step → wall, portal, and light detection run together (seconds, spinner) → guided review opens on Walls.

- **Grid confirmation:** the detected grid is drawn over the battlemat. The GM sees the top size plus up to 3 runner-up sizes (click to preview) and a free-entry pixels-per-grid field. No confidence scores are shown, because they don't flag the failure cases, and there is no grid offset. A typed size that doesn't tile the image is accepted, with a warning that importers will stretch the map slightly.
- **Grid change after review starts:** the GM must confirm first. The change then discards the whole draft, including GM edits and all sign-offs, and re-runs detection. The GM's wall strategy choice is kept.
- **Wall re-detect:** this happens only when the GM switches **wall strategy**, because detection is deterministic. It replaces all walls and object outlines, including GM-drawn or edited ones, so no duplicates or overlaps appear. It also re-runs portal detection and cut-at-portals, which replaces all portals. It clears the Walls and Portals sign-offs and leaves lights untouched. If GM edits exist in either category, a confirmation lists what will be lost.
- **Strategy switch:** it is shown only on the Walls step, with the auto-picked strategy marked. GM-facing labels: **"Floor outline"** (floor boundary), "Best when the map sits on a plain background", and **"Wall centrelines"** (paired edges), "Best for thick drawn walls".

Added the glossary term **Wall strategy**.