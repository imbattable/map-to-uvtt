# 04: Detect sight leaks

**What to build:** Show where a clear or blocked sight line disagrees with a reviewed expectation, even when wall F1 rounds to 1.000. Establish the shared probe reporting used for subsequent gameplay checks.

**Blocked by:** 02: Compare runs and flag regressions.

**Status:** resolved

- [x] Define reviewed probes separately from the detector and answer key. Give each a stable ID, case, grid-unit coordinates, expected outcome and applicable portal states. Record the probe version and reject invalid definitions or incompatible comparisons.
- [x] Test clear and blocked sight lines against structural segments and closed portal bounds. Ignore object outlines and open portals. Do not bridge gaps with the wall-scoring tolerance.
- [x] Show probe results for both strategies and Auto in reports. Mark failed lines, intersection points or measured gaps on aligned overlays with a distinct legend.
- [x] Compare probes by ID. Newly failed checks return regression status; existing failures remain visible even on a passing self-comparison. Missing required results make comparisons incomplete. Keep gameplay verdicts separate from wall metrics.
- [x] Document adding and reviewing a sight probe. Synthetic tests cover a sub-tolerance leak, an obstructed clear line, an optional outline, portal states and an unchanged known failure.

## Comments

**2026-12-19:** Implemented in `0290f12` with Astra code review fixes in `9ee5fd8` and `627aacd`. Verified at `627aacd`: 364 tests pass without art; core 01–05 self-comparison reports 105 passed and 57 existing failures with zero regressions (exit 0).
