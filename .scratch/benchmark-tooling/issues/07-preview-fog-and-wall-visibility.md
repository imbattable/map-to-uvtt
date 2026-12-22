# 07: Preview fog and measure painted wall visibility

**What to build:** Let a reviewer see the answer key and both drafts from the same viewpoint and judge whether the painted wall remains visible without revealing what lies beyond it.

**Blocked by:** 04: Detect sight leaks.

**Status:** resolved

- [x] Require `--render` with `--fog`. Save matched views of the key, Floor boundary and Paired edges for every configured viewpoint, using identical portal states and image alignment.
- [x] Mask areas outside the visible region. Label the previews as line-of-sight simulations, not VTT screenshots. Report missing viewpoints explicitly without polluting JSON stdout.
- [x] Sample designated painted faces in grid units. Report visible fraction and required minimum per viewpoint, and separately verify that designated points beyond the wall are hidden. Judge against probe expectations rather than key F1.
- [x] Mark failed samples and sight lines on the previews. Include measured results in text, JSON and comparison verdicts.
- [x] Document viewpoint configuration and interpretation. Synthetic tests cover a face hidden at its base, revealed at its far edge, visibility leaking beyond the wall, missing viewpoints and invalid flag combinations.

## Comments

**2026-12-19:** Implemented in `818dee6` with Astra code review fixes in `9ee5fd8`. Verified at `627aacd`: 364 tests pass without art; clean core 01–05 renders (`benchmark\bt-verified-reference`, `benchmark\bt-verified-candidate`) each generated 59 PNGs including 39 fog previews, and focused case 05 ran visibility probes across all three strategies (43 passed, 14 existing failures, exit 0).
