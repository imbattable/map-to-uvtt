# 01: Grid "Other" field

Spec: [Import-check feedback](../spec.md)

**What to build:** When none of the grid guesses is right, the GM picks "Other" in the grid step and types a whole-number pixels-per-grid. The typed size previews, warns, and confirms exactly like a picked guess. It came from 04 Lake Tower, where every guess was wrong and the right size was 100.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] The grid step offers "Other" next to the detected size and runner-ups, with a whole-number input
- [ ] A typed size previews the grid on the canvas like a picked guess
- [ ] The not-tiling warning applies to a typed size
- [ ] Confirming a typed size runs detection with that grid, same as a picked guess
- [ ] Decimal and non-positive input is rejected
- [ ] Browser e2e test covers typing a size, previewing it, and confirming it

## Comments

- 2026-11-22: Resolved. Built via `/implement-spec` on `import-check-feedback`; code-review findings fixed in `202affc`.
