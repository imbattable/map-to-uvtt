# 11: Export target, feet per square, and ambient

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** The GM picks a per-draft export target: Smoke & Spectre (the default) or Foundry. The target decides the unit light range is shown and edited in (feet vs. squares), the unit written to the file, the dialog notes, and the file name. The GM can set feet per square (default 5) and an optional ambient setting, collapsed on the Lights step.

**Blocked by:** 09 (Detect and export lights).

**Status:** resolved

- [ ] Per-draft settings: export target (Smoke & Spectre / Foundry, default Smoke), feet per square (integer, default 5), and ambient (`baked_lighting`, `ambient_light`)
- [ ] The Lights panel shows and edits range in feet for Smoke and in squares for Foundry; the draft always stores squares, so toggling converts with no loss
- [ ] Export writes range as squares × feet per square, rounded to an integer, for Smoke, and as squares for Foundry; the target changes nothing else in the file
- [ ] The summary dialog has a target toggle that updates the notes and file name and doesn't clear anything
- [ ] Target notes: Smoke gets the windows note; both targets get the ambient-not-read note; Foundry gets "Foundry import is untested". Notes are never written into the file
- [ ] File name: `<stem>-smoke.uvtt` or `<stem>-foundry.uvtt`
- [ ] Ambient is collapsed on the Lights step with a note that neither importer reads `environment`; export writes it
- [ ] pytest: the default flame exports with range 40 (Smoke, 5 ft) and 8 (Foundry); feet per square changes the Smoke range; the notes per target
- [ ] Playwright: toggle the target in the dialog → the range display, notes, and downloaded file name change

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
