# Detection quality notes

The GM's observations on detection quality, collected while using the tool. Numbers (`#n`) are referenced by tickets in `issues/`. Earlier input: #18 in the [import-check notes](../import-check-feedback/notes.md), now [ticket 01](./issues/01-why-04-05-score-badly.md).

1. **Dents next to portals (Floor boundary).** Where a portal sits between two parallel walls, the walls get dents. Some wall points sit on the floor side of the drawn wall instead of inside it. Seen on 01 Weeping Crypt. Source: #5 and #7.3 in the [co-visible editor feedback](../co-visible-editor-feedback/notes.md).
   - **GM's hunch:** the parallel walls are detected, and a portal between them joins them. Then the walls get moved into the thick wall, but the points that connect to the portal stay where they were, which creates the dents.
   - **Known fact:** the Floor boundary inset (`INSET` in `wall_detect.py`) is applied before `detect_portals` runs, so the order in the hunch can't happen literally. The cause still needs finding.
   - **Wanted outcome:** the walls stay straight and parallel, and the portal is stretched to meet them.
   - Tracked in [ticket 02](./issues/02-wall-sections-detected-as-outlines.md).
2. **Wall sections detected as object outlines, and missed portals.** Re-check of the five core maps in the co-visible editor (#7 in the [co-visible editor feedback](../co-visible-editor-feedback/notes.md)):
   1. 01, mid-map at cells 12,15; 13,15; 11,16; 12,16; 13,16; 11,17; 12,17: object outlines rather than solid walls (Floor boundary).
   2. 01 at 9,1; 10,1; 9,2; 10,2: a portal and an object outline overlaid instead of a solid wall (Floor boundary).
   3. 01: random dents in the walls, where points are on the floor side instead of the wall side of the drawn walls (see #1).
   4. 02 (Wall centreline): sections of wall come out as object outlines instead of solid walls. These are the inner vertical walls 5,1–6,5 and 11,9–12,13, the horizontal wall 6,8–7,9, and the outer wall 1,13–1,14.
   5. 02 (Wall centreline): slim portals aren't detected. Floor boundary detects a few internal portals, but not all.
   6. 03: walls are still broken by object outlines in random places.
   7. 04: detection got a bit better with the accurate manual grid (the map is 100 px/grid, and detection guesses factors of 120 px). Still not usable. See [ticket 01](./issues/01-why-04-05-score-badly.md).
   8. 05: also unusable. See [ticket 01](./issues/01-why-04-05-score-badly.md).
   - Items 1–6 are tracked in [ticket 02](./issues/02-wall-sections-detected-as-outlines.md).
