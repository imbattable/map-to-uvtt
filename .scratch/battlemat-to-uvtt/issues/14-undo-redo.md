# Undo and redo

Type: grilling
Status: resolved

## Question

Can the GM undo and redo edits during review, and what does that cover? [Review and sign-off UI behaviour](06-review-ui-prototype.md) lets the GM edit geometry and UVTT attributes directly, and clears a category's sign-off on edit. [Detection run and re-detect flow](12-detection-run-flow.md) lets a grid change or a wall strategy switch discard edits after a confirmation. [Tech stack](07-tech-stack.md) has the browser hold and autosave the draft.

Decide:

- whether undo/redo exists in v1 at all;
- which actions it covers: geometry edits, attribute edits, door/window toggles, sign-offs, wall strategy switches, grid changes;
- whether undoing an edit restores a sign-off that the edit cleared;
- how much history to keep, and whether it survives a page reload through the autosave.

## Answer

Undo and redo are in v1 (Ctrl+Z / Ctrl+Shift+Z plus toolbar buttons). Each step is a snapshot of the draft and sign-off state, held in the browser.

- **What counts as one step:** any change to the draft or sign-off state:
  - a geometry drag (move, add, split) or a delete;
  - an attribute change, counted when the GM presses Enter or leaves the field;
  - a door/window toggle;
  - a per-draft setting, such as export target, feet per square or ambient light.

  A new edit clears the redo stack.
- **Sign-offs and resets:** signing off or un-signing a category, a wall strategy switch, and a grid change are each one undoable step. The confirmations from [Detection run and re-detect flow](12-detection-run-flow.md) stay, but act as warnings rather than the last chance to back out. Undoing a strategy switch or grid change restores the previous snapshot without re-running detection.
- **Sign-off restore:** undoing an edit restores the sign-off that the edit cleared.
- **One history:** a single linear history covers all three categories. If an undo or redo changes a category other than the one on screen, the guided review switches to that step and briefly highlights the affected feature.
- **Labels:** the undo/redo tooltips name the step, e.g. "Undo: move wall" or "Redo: sign off Portals".
- **Depth and persistence:** up to 100 steps, oldest dropped first. History lives in memory only and isn't autosaved, so a reload restores the autosaved draft with an empty history. This keeps local storage within its quota.
- **Discard and start over:** stays a hard reset behind its own confirmation. It clears the history and can't be undone.
