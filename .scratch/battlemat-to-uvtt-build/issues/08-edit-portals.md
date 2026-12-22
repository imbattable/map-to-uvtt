# 08: Edit portals

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** On the Portals step the GM adds, moves, and deletes portals, toggles a portal between door and window, and edits every UVTT portal field. The GM adds secret doors by hand this way. When exporting for Smoke & Spectre, the summary warns that windows import as open doors.

**Blocked by:** 07 (Detect and export portals).

**Status:** resolved

- [ ] Add a portal on the canvas, move it, and delete it
- [ ] The door/window toggle sets `closed` (door = true, window = false)
- [ ] The panel edits position, both bounds endpoints, rotation, `closed`, and `freestanding`; a change applies on Enter or when the field loses focus
- [ ] Deleting a portal leaves the wall gap; the GM can close it by hand
- [ ] The summary dialog shows "N windows will import as open doors; use *Enable Window*" when the export target is Smoke & Spectre and N > 0
- [ ] pytest: the summary counts doors and windows separately, and the Smoke windows note appears only when there are windows
- [ ] Playwright: toggle a door to a window, edit a bounds endpoint, delete a portal, export, and check the file and the dialog note

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
