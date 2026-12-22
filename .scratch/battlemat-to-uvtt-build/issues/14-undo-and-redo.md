# 14: Undo and redo

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** The GM can undo and redo any change to the draft or sign-off state with Ctrl+Z / Ctrl+Shift+Z or toolbar buttons. History is one linear, in-memory list of snapshots. Undo and redo jump to the review step they affect and briefly highlight the feature.

**Blocked by:** 12 (Sign-off and export gating), 13 (Autosave, discard, and grid change).

**Status:** resolved

- [ ] Each step is a snapshot of the draft plus sign-off state, up to 100 steps, oldest dropped first
- [ ] One step is: a geometry drag, add, split, or delete; an attribute commit (Enter or leaving the field); a door/window toggle; a per-draft setting change; a sign-off or un-sign-off; a strategy switch; or a grid change
- [ ] A new step clears the redo stack
- [ ] Undo and redo restore snapshots and never re-run detection; undoing an edit restores the sign-off that edit cleared
- [ ] If an undo or redo affects a different category, the guided review switches to that step and briefly highlights the feature
- [ ] Tooltips name the step, e.g. "Undo: move wall", "Redo: sign off Portals"
- [ ] The strategy-switch and grid-change confirmations stay
- [ ] History is not autosaved: a reload starts empty. "Discard and start over" clears it and can't be undone
- [ ] Playwright: undo an edit restores the cleared sign-off; undo on another category jumps to its step; undo a strategy switch restores the old walls and portals; redo; history is empty after a reload

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
