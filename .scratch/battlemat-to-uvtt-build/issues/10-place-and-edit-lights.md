# 10: Place and edit lights

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** On the Lights step the GM places lights by clicking, moves and deletes them, and edits every UVTT light field, to fix unlit torches the detector missed and yellow decorations it picked up by mistake.

**Blocked by:** 09 (Detect and export lights).

**Status:** resolved

- [ ] Clicking places a light with the same defaults as a detected flame
- [ ] Lights can be moved by dragging and deleted
- [ ] The panel edits position, range, intensity, colour, and shadows; a change applies on Enter or when the field loses focus. Range is shown in feet for now (squares × feet per square), and the draft stores squares
- [ ] Colour input is normalised to `ffRRGGBB` on export
- [ ] Playwright: place, move, edit, and delete a light, export, and check the lights in the file

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
