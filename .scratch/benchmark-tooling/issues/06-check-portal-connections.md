# 06: Check portal connections and operation

**What to build:** Identify doors and windows that match the answer key by centre but leave a gap at a wall or remain blocked when opened.

**Blocked by:** 04: Detect sight leaks.

**Status:** resolved

- [x] Check each intended portal endpoint against its structural wall within numeric precision, including contact along a segment at a T-junction. Do not use centre-match or wall-scoring tolerances to forgive detached ends.
- [x] Test the same designated crossing twice: blocked with the portal closed and clear with it open. Fail if a structural wall still spans the open portal. Report a missing expected portal explicitly.
- [x] Mark failed endpoints, measured distances and obstructed crossings on overlays. Include each probe's result in text, JSON and regression verdicts independently of portal match counts.
- [x] Document the two-state check. Synthetic tests cover a correctly connected portal, a valid T-junction, a detached endpoint and an open door blocked by an uncut wall.

## Comments

**2026-12-19:** Implemented in `8e810ca` with Astra code review fixes in `9ee5fd8` and `627aacd` (comparing matched portal endpoints independent of bounds order). Verified at `627aacd`: 364 tests pass without art, and core 01–05 self-comparison exited 0 with 105 passed and 57 existing failures.
