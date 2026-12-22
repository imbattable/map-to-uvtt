# 09: Detect and export lights

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** Detection now finds lights at flames, and the Lights step of the guided review shows them on the canvas, with their attributes in the panel. Export writes them, with range in feet for Smoke & Spectre (the default export target, at the default 5 feet per square). A wall strategy switch leaves lights untouched.

**Blocked by:** 03 (Wall detection and Walls review), 04 (Export a walls-only UVTT file).

**Status:** resolved

- [ ] Light detection finds small bright warm blobs (ported from the bake-off branch) and returns them from `detect`
- [ ] Every light starts at range 8 grid squares, intensity 1, colour `ffffb450`, and shadows `true`; blob size and colour don't change them
- [ ] The draft always stores range in grid squares
- [ ] The Lights step shows lights as an overlay and shows their attributes when one is selected
- [ ] Export writes lights with colour `ffRRGGBB` and range = squares × 5, rounded to an integer; rounding that changes a value is reported as a value-changing fix
- [ ] pytest: a synthetic flame is found with the defaults; the default flame exports with range 40; the colour format
- [ ] Playwright: the Lights step shows the detected lights, and the exported file contains them

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
