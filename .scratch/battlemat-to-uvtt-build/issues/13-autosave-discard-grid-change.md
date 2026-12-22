# 13: Autosave, discard, and grid change

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** The draft and sign-offs survive a reload: they are autosaved to local storage, keyed by battlemat, and restored when the GM reopens the same battlemat. "Discard and start over" throws the draft away behind a confirmation. After review has started, the GM can go back and change the grid: after a confirmation, the whole draft and all sign-offs are discarded and detection re-runs, keeping the chosen wall strategy.

**Blocked by:** 02 (Detect and confirm the grid), 12 (Sign-off and export gating).

**Status:** resolved

- [ ] The draft (including per-draft settings) and sign-off state are autosaved to local storage, keyed by battlemat, on every change
- [ ] Reopening the same battlemat restores the autosaved draft and sign-offs
- [ ] "Discard and start over" asks for confirmation, then clears the saved draft and returns to grid confirmation
- [ ] The grid can be changed after review starts; a confirmation warns that the draft, GM edits, and sign-offs will be discarded; detection then re-runs on the new grid with the stored wall strategy
- [ ] Playwright: edit and sign off → reload → state restored; discard → back to the grid step; grid change → new draft, sign-offs cleared, strategy kept

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
