# Wall clean-up rules

Type: grilling
Status: resolved
Blocked by: 05

## Question

Which clean-up rules turn the classical wall output into walls the GM wants to review? [Detection approach bake-off](05-detection-bake-off.md) settled centrelines, collinear merging, and half-grid snapping; it outputs unjoined 2-point segments. Decide:

- whether a wall is cut where a detected portal sits, or the portal just overlaps it;
- whether segments are joined into corners/polylines;
- what happens to short or isolated segments, which are mostly furniture edges (rugs, tables, benches) on painted maps: drop, flag, or keep;
- whether curved walls (Lake Tower's round tower) get any special handling.

Judge against how both importers read walls and portals ([UVTT format findings](../research/uvtt-format-capabilities.md), [Smoke & Spectre findings](../research/smoke-and-spectre-import.md)) and against the bake-off overlays on the `prototype/detection-bake-off` branch.


## Answer

Clean-up runs on detector output only: the first detection and every strategy-switch re-detect. It never rewrites walls the GM has drawn or edited. Steps, in order:

1. **Centrelines, collinear merge, half-grid snap** (from [Detection approach bake-off](05-detection-bake-off.md)).
2. **Hygiene:** silently drop zero-length segments and clip walls to the map rectangle, because Foundry drops walls that lie outside it.
3. **Join:** chain segments that share an endpoint (exact after the snap) into polylines, keeping corners. Split where three or more segments meet. This gives one Smoke Curve per run of wall and closes light leaks at corners.
4. **Classify** each connected group. If its bounding box is at most 2 grid on its longest side, it becomes an **object outline** (`objects_line_of_sight` layer): benches, tables, pillars. Everything else is a structural wall (`line_of_sight`). Short stubs attached to a structural wall stay walls. Nothing is dropped; the GM deletes, promotes, or exports object outlines in review.
5. **Cut at portals:** cut structural walls where each portal sits and snap the portal's two `bounds` endpoints to the cut ends, so an open door actually opens in both importers. Cutting comes after classifying, so a short wall between two doors isn't mistaken for an object. If the GM deletes a portal, the gap stays and the GM closes it by hand.

**Curved walls** get no special handling in v1. The snap staircases them, and the GM redraws them in review. Curve fitting is out of scope.

Added the glossary term **Object outline**.
