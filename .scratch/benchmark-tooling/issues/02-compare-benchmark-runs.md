# 02: Compare runs and flag regressions

**What to build:** Let a developer compare the current run with a saved reference and see which battlemat, wall strategy and metric changed, even when Auto switches strategies.

**Blocked by:** 01: Select and render benchmark cases.

**Status:** resolved

- [x] `--compare <reference directory>` matches selected cases by ID without running the old detector. Compare Floor boundary and Paired edges independently, plus current Auto against reference Auto. Support simultaneous candidate rendering without modifying the reference.
- [x] Validate report version, input and key fingerprints, grid, scoring tolerances, probe version and completeness. Show both revisions; differing code revisions alone are valid. Reject missing selected cases rather than silently skipping them.
- [x] In text and JSON show old value, new value, signed delta and verdict per metric. Report strategy switches, grid choices, object outlines and lights alongside results. Distinguish focused comparisons from full-suite passes.
- [x] Fail on any decrease in unrounded structural or combined wall precision, recall or F1, or matched portals; also fail on increased missed or extra portals, near-miss ends or maximum dent. Gains elsewhere cannot cancel a regression.
- [x] Exit 0 for complete passing comparisons, 1 for regressions and 2 for invalid or incomplete comparisons. Never promote a candidate automatically.
- [x] Document comparison and exit codes. Synthetic tests cover identical runs, reordered cases, an Auto switch, a regression hidden by rounding, missing inputs and incompatible references in both output modes.

## Comments

**2026-12-19:** Implemented in `075b519` with Astra code review fixes in `9ee5fd8`. Verified at `627aacd`: 364 tests pass without art; core 01–05 comparison (`benchmark\bt-verified-reference` vs `benchmark\bt-verified-candidate`) exited 0 with byte-identical reports, 165 unchanged metrics and no regressions; focused case 05 exited 0 with 33 unchanged metrics across three strategies.
