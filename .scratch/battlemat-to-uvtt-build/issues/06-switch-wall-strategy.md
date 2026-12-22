# 06: Switch wall strategy

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** On the Walls step only, the GM can switch the wall strategy between **"Floor outline"** ("Best when the map sits on a plain background") and **"Wall centrelines"** ("Best for thick drawn walls"), with the auto-picked one marked. Switching calls wall re-detect and replaces all walls and object outlines, including GM-made ones. If GM edits exist, a confirmation lists what will be lost first. Lights are untouched. Portal replacement is added in 07; sign-off clearing in 12.

**Blocked by:** 03 (Wall detection and Walls review).

**Status:** resolved

- [ ] The wall re-detect call takes the battlemat, the confirmed grid, and the chosen strategy, and returns walls and object outlines (with full clean-up), never lights
- [ ] The switch appears only on the Walls step, with GM-facing labels and hints as above, and the auto-picked strategy marked
- [ ] The switch replaces all walls and object outlines, so no duplicates or overlaps appear
- [ ] When GM-made or GM-edited walls exist, a confirmation lists what will be lost before the switch
- [ ] The chosen strategy is stored in the draft
- [ ] pytest: re-detect with each strategy on a synthetic map returns walls and no lights
- [ ] Playwright: edit a wall → switch strategy → the confirmation lists the edit → confirm → walls are replaced

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
