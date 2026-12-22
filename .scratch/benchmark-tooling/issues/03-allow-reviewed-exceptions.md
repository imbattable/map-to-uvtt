# 03: Allow reviewed exceptions

**What to build:** Let a reviewer accept a measured tradeoff, such as lower wall recall to reveal painted brickwork, without weakening other checks.

**Blocked by:** 02: Compare runs and flag regressions.

**Status:** resolved

- [x] Document an explicit, reviewable exception format and how to apply it. Require a specific reference, case, strategy, metric, permitted bound and non-empty reason. Reject malformed or mismatched exceptions with a diagnostic.
- [x] Apply the bound to the unrounded result. Keep actual values, deltas, reasons and accepted verdicts visible separately from unchanged results and regressions in text and JSON.
- [x] A wall-score exception cannot suppress a portal regression, a sight leak or any other failure. An exceeded bound still fails. Never edit the answer key, replace the reference or infer approval from an earlier run.
- [x] Synthetic tests cover the exact bound, a value just outside it, wrong scope, missing reason and a second simultaneous regression. Verify exit codes with and without approval.

## Comments

**2026-12-19:** Implemented in `e668841` with Astra code review fixes in `9ee5fd8`. Verified at `627aacd` by the synthetic test suite (364 tests passing without art, including `tests/test_benchmark_exceptions.py`).
