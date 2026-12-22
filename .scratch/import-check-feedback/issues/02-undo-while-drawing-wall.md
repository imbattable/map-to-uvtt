# 02: Undo while drawing a wall

Spec: [Import-check feedback](../spec.md)

**What to build:** While a wall is being drawn, Backspace and Ctrl-Z remove its last point and Esc cancels the wall. Ctrl-Z no longer undoes the committed edit made before the wall was started. Once no wall is in progress, undo and redo work as before, and a finished wall is one undo step.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] Backspace removes the last point of the wall in progress
- [ ] Ctrl-Z removes the last point of the wall in progress and leaves history untouched
- [ ] Esc discards the wall in progress
- [ ] With no wall in progress, Ctrl-Z / Ctrl-Y undo and redo history as before
- [ ] Finishing a wall records one history step; one Ctrl-Z afterwards removes the whole wall
- [ ] Browser e2e test: make an edit, start a wall, Ctrl-Z/Backspace pop points, and the earlier edit survives

## Comments

- 2026-11-22: Resolved. Built via `/implement-spec` on `import-check-feedback`; code-review findings fixed in `202affc`.
