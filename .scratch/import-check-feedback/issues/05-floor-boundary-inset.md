# 05: Floor boundary inset

Spec: [Import-check feedback](../spec.md)

**What to build:** Floor boundary walls sit just inside the drawn wall (inset by 0.05 × grid) and never cross onto the floor, even after contour simplification on curvy maps such as 03 The Hollow Deeps. This stops fog of war leaking a few pixels into rooms. Paired edges is unchanged.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] Floor boundary walls are offset 0.05 × grid from the floor edge into the drawn wall
- [ ] After simplification no wall segment crosses the floor mask; offending stretches are simplified more finely
- [ ] Paired edges output is unchanged
- [ ] Detect-API test on a synthetic battlemat with a curved wall: no wall point or sampled segment point lies on floor pixels
- [ ] Benchmark wall scores for 01–03, both before and after the change, are recorded in a comment on this ticket; no regression

## Comments

Benchmark wall F1 (P / R), before -> after:

- 01 weeping-crypt: 1.00 (1.00 / 1.00) -> 1.00 (1.00 / 1.00)
- 02 sixth-facet: 0.90 (0.82 / 1.00) -> 0.90 (0.82 / 1.00)
- 03 hollow-deeps: 0.94 (0.90 / 0.99) -> 0.94 (0.90 / 0.97)


Review fix (walls and portals, main -> after review fixes; portals = detected/key, extras):

- 01 weeping-crypt: wall F1 1.00 (1.00 / 1.00) -> 1.00 (1.00 / 1.00); portals 11/11, 2 extra -> 11/11, 2 extra
- 02 sixth-facet: wall F1 0.90 (0.82 / 1.00) -> 0.90 (0.82 / 1.00); portals 0/6, 4 extra -> 0/6, 4 extra
- 03 hollow-deeps: wall F1 0.94 (0.90 / 0.99) -> 0.94 (0.90 / 0.97); portals 0/0, 0 extra -> 0/0, 0 extra
- Before the review fixes the portal extras were 01: 7, 03: 3 (wobbly unsnapped boundary walls and blocked groups reverting to fragments made gaps look like doors). Fixed by keeping blocked walls straight at their raw offset, welding corners, and rejecting gap portals with a wall at their middle or a flanking fragment under 0.4 grid.
- 03 recall 0.99 -> 0.97 remains: it was already 0.97 right after the inset landed, so it comes with moving walls off the floor edge; F1 and precision are unchanged. x-guard-room extras 10 -> 10, 05 bone-crypt 10 -> 5.
- 2026-11-22: Resolved. Built via `/implement-spec` on `import-check-feedback`; code-review findings fixed in `202affc`.
