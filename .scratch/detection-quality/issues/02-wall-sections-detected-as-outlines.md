# 02: Wall sections detected as object outlines

Source: #1 and #2 in [notes.md](../notes.md), from the [import-check ticket 11](../../import-check-feedback/issues/11-recheck-broken-walls.md) re-check.

**Type:** research

**What to find out:** The co-visible editor showed that the "broken walls" (#9 in the [import-check notes](../../import-check-feedback/notes.md)) were real and not a display artefact. Stretches of solid drawn wall come out of detection as object outlines, or as a portal overlaid on an outline, instead of as structural walls. Find out why detection classifies them that way, and what would fix it. Cell coordinates are column,row in grid cells.

- **01 Weeping Crypt, Floor boundary:**
  - mid-map cells 12,15; 13,15; 11,16; 12,16; 13,16; 11,17; 12,17 are object outlines, not structural walls
  - cells 9,1; 10,1; 9,2; 10,2 are a portal plus an object outline, not a solid wall
  - dents where wall points sit on the floor side of the drawn wall (see #1 in notes.md for the hunch and the wanted outcome)
- **02 Sixth Facet, Wall centreline:** outline sections in place of solid walls on
  - the inner vertical walls 5,1–6,5 and 11,9–12,13
  - the horizontal wall 6,8–7,9
  - the outer wall 1,13–1,14
- **02 Sixth Facet, portals:** slim portals aren't detected with Wall centreline. Floor boundary finds some internal portals, but not all.
- **03 Hollow Deeps:** walls are broken by object outlines in random places.

04 Lake Tower and 05 Bone Crypt are still unusable. That's covered by [ticket 01](./01-why-04-05-score-badly.md), not here.

**Blocked by:** None (can start immediately).

**Status:** superseded

**Superseded by:** [detection-quality spec](../spec.md)

- [ ] For each listed spot, the reason detection produced an outline (or portal) instead of a structural wall is named
- [ ] The cause of the dents on 01 is named
- [ ] Candidate fixes are listed with expected impact on benchmark wall scores for 01–03
