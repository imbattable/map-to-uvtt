# 04: Separate painted portals from furnishings

**What to build:** The GM gets portals at real openings in painted walls, not on furniture, stair details or patterned floors.

**Blocked by:** 01: Freeze reviewed baselines

**Status:** resolved

- [x] Start with failing synthetic tests for painted openings and plausible decorative lookalikes. Use general image evidence; preserve the existing wall or opening when evidence is ambiguous.
- [x] Auto matches all 53 Izudin ground-floor portals, 7 basement portals, 6 Sixth Facet portals and 5 Lake Tower portals, with zero extras on each. Include windows without requiring type classification.
- [x] Selected single and double doors attach at both ends and block only when closed. Verify nearby sight lines and passage clearance; restrict wall changes to portal attachment and operation.
- [x] Compare both strategies and Auto with the frozen references under the spec's regression rules. Inspect input, key, drafts and available fog previews. Record before/after results and unresolved examples.

## Comments

Reviewed local evidence: `benchmark\da-20261220\da04-followup\review.md`,
`summary.md`, `ground-fixes.jpg` and per-case reports; see `da04-jambs`
for the unchanged core overlays and fog comparison. Against `8db5e5d`,
Auto TP/FN/FP: ground 35/18/48 → 53/0/0, basement 6/1/29 → 7/0/0,
Sixth 4/2/6 → 6/0/0, Tower unchanged 5/0/0. All 16 selected operation
checks pass; no new probe failures. Sixth hall sight and fog still fail.

`run.py da04-followup` exit 1: 17 cases exit 0 including all five core;
both Izudin cases exit 1 for candidate paired/Auto ground wall precision
(0.641183 → 0.639860) and basement near misses (165 → 181), respectively.
`audit.py da04-followup` exit 0. No exceptions. 40 focused tests passed,
including mixed door styles, obstructed jambs and offset wall attachment.
