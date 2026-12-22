# 05: Check room enclosure and passages

**What to build:** Tell the GM whether a token can escape a sealed room or reach the other side of an intended passage, including routes that turn corners.

**Blocked by:** 04: Detect sight leaks.

**Status:** resolved

- [x] Check free-space connectivity between designated interior and exterior points with portals closed, and between points on either side of an intended open passage. Use explicit expectations, not an assumption that every room is sealed.
- [x] Respect structural walls and portal bounds, not optional object outlines. Preserve small real gaps instead of sealing them with a scoring tolerance or coarse raster.
- [x] Report failures by probe ID with a witness path for an escape or measured obstruction evidence for a blocked route. Show the evidence on overlays and include verdicts in text, JSON and regression exit status.
- [x] Document probe setup. Synthetic tests distinguish a sealed room from one with a small gap, a winding open route from a blocked one, and an open passage from one blocked by a false portal.

## Comments

**2026-12-19:** Implemented in `0e8e97b` with Astra code review fixes in `9ee5fd8`. Verified at `627aacd`: 364 tests pass without art; enclosure and open-passage probes ran cleanly across core 01–05 (105 passed, 57 existing failures, exit 0) and focused case 05 (43 passed, 14 existing failures across three strategies).
