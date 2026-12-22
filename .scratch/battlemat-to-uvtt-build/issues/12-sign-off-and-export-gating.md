# 12: Sign-off and export gating

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** The GM signs off each feature category (walls, portals, lights) explicitly in the guided review. Any edit in a signed-off category clears its sign-off. Export becomes available only when all three are signed off.

**Blocked by:** 05 (Edit walls), 06 (Switch wall strategy), 08 (Edit portals), 10 (Place and edit lights), 11 (Export target, feet per square, and ambient).

**Status:** resolved

- [ ] Each review step has a sign-off control, and the GM can undo a sign-off
- [ ] Any edit in a category (geometry, attribute, door/window toggle, object outline promotion, objects-as-walls opt-in) clears that category's sign-off
- [ ] A wall strategy switch clears the Walls and Portals sign-offs and keeps Lights
- [ ] Switching the export target, in the Lights step or in the dialog, keeps the Lights sign-off
- [ ] Export is disabled until walls, portals, and lights are all signed off
- [ ] After export, the draft and sign-offs stay as they were
- [ ] Playwright: export is disabled → sign off all three → enabled → edit a wall → Walls sign-off cleared and export disabled; a strategy switch clears Walls and Portals only

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
