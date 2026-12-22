# Structural wall conformity

As a GM, I want detected walls to follow the room faces so that sight stops
at solid walls and doorways open without extra corners or manual repair.

## Geometry

- Apply to detected structural walls only. Keep the existing reveal. Do not
  snap to the grid, change object outlines, modify user edits or add controls.
- Remove unsupported inward and outward dents, spurs and diagonal shortcuts.
  On confirmed straight runs, allow at most 0.05 grid squares of deviation
  from the surrounding face. Do not flatten real recesses, curves or diagonals.
- Close confirmed wall breaks, not passages. Check the editor and exported
  UVTT independently. Repair display-only seams without changing valid geometry.
- Square jambs where the art supports them. Preserve real doors, opening width,
  exact wall contact, closed sight blocking and open passage. Keep the three
  marked portal centres within 0.06 squares of their answer-key centres.
  Removing false portals caused by printed labels is acceptable.

## Acceptance

Use a fresh baseline of every registered battlemat in Auto, Floor boundary
and Paired edges. No unrounded score may decrease in quality and no passing
probe may fail. No map-specific detector rules or benchmark exceptions.

Compare the Weeping Crypt editor and export at the seven marked locations:
the northwest room's west seam and north dent, its south doorway, the north
edge of the open connector, both doors of the east corridor and the vertical
wall south of its east door. Verify each is fixed or already correct.

Have Astra 6.3 inspect before/after renders against the battlemats and keys.
Check every additional confirmed example of the same defects. Protect the
curved projections in Hollow Deeps and real entrances in Bone Crypt. Record
unrelated errors and any unresolved conflicts separately. Add synthetic
regressions that run without licensed artwork.
