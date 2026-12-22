# 08: Validate the five core battlemats

**What to build:** Give reviewers a repeatable local procedure for checking detection changes across all five core battlemats, with evidence that known defects remain visible even when scores do not change.

**Blocked by:** 05: Check room enclosure and passages; 06: Check portal connections and operation; 07: Preview fog and measure painted wall visibility.

**Status:** resolved

- [x] Record reviewed, versioned probe definitions independently of detector code and answer keys. Use grid coordinates and explicit gameplay expectations, not the current detector's output as the expected result.
- [x] Create a reference and compare the same revision against it on all five core battlemats. Verify zero deltas for both strategies and Auto, no new failures and exit 0. Show at least one existing defect reported in both runs.
- [x] Inspect Weeping Crypt's connector gaps, Lake Tower's divider and five portals, and Bone Crypt's nine painted brick runs and four open passages. Check Sixth Facet and Hollow Deeps alongside them. Record results and explain score versus visibility differences.
- [x] Document the local reference, focused rerun, full comparison and visual review procedure, including worktree setup, troubleshooting missing art and distinguishing known defects from regressions.
- [x] Verify the normal automated checks still run without licensed art. Keep benchmark runs opt-in and all artwork and rendered previews out of version control. Do not change detector, editor, importer, answer keys or grid-lattice behavior.

## Comments

**2026-12-19:** Implemented in `d19819c` with Astra code review fixes in `9ee5fd8` and `627aacd`. Verified at clean revision `627aacd`:
- Core 01–05 (`benchmark\bt-verified-reference` vs `benchmark\bt-verified-candidate`): exit 0, byte-identical reports, 165 unchanged metrics, 105 passed and 57 existing failures, no regressions, 59 PNGs each (including 39 fog previews).
- Focused case 05: 33 unchanged metrics, 43 passed and 14 existing failures across three strategies.
- Automated checks: 364 tests passed without licensed art; no artwork or renders committed.
