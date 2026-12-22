# 04: Cursor coordinate readout

Spec: [Import-check feedback](../spec.md)

**What to build:** The status area shows the cursor position in battlemat pixels and the grid cell under it, correct at any zoom and pan.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] The readout shows battlemat-pixel x/y and grid cell (e.g. `x 1234, y 567 · cell 12,5`)
- [ ] Values stay correct after zooming and panning
- [ ] The readout is blank or hidden when the cursor is off the battlemat
- [ ] Browser e2e test checks the readout at a known point, before and after zoom

## Comments

- 2026-11-22: Resolved. Built via `/implement-spec` on `import-check-feedback`; code-review findings fixed in `202affc`.
