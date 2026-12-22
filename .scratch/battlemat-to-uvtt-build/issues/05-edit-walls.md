# 05: Edit walls

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** On the Walls step the GM corrects the draft directly on the canvas and in the attribute panel: draw new walls, drag points, split walls, and delete walls; edit coordinates in grid units; move an object outline to the structural layer or delete it. An opt-in checkbox exports all object outlines as structural walls.

**Blocked by:** 03 (Wall detection and Walls review), 04 (Export a walls-only UVTT file).

**Status:** resolved

- [ ] Add a wall by drawing on the canvas; move points by dragging; split a wall; delete walls
- [ ] Edit wall coordinates in grid units in the panel; a change applies on Enter or when the field loses focus
- [ ] Promote an object outline to the structural layer, or delete it
- [ ] GM-drawn and GM-edited walls are tagged so that clean-up never rewrites them
- [ ] The opt-in "export object outlines as walls" setting (off by default) makes export write them all to `line_of_sight` and leave `objects_line_of_sight` empty
- [ ] pytest: export with the opt-in on and off
- [ ] Playwright: draw, drag, split, and delete a wall, promote an object outline, then export and check the walls in the file

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
