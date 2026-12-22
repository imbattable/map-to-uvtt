# 01: Select and render benchmark cases

**What to build:** Let a reviewer run one or more battlemats or the whole suite and save a reference that shows exactly what was scored. Capture the production drafts once for scoring, storage and rendering.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Accept repeatable `--case` selectors by full ID or unique numeric prefix. Reject unknown and ambiguous selectors. Identify focused runs and keep core, extra and generator results separate.
- [x] Preserve existing no-flag scoring, JSON output, benchmark folder overrides and normal missing-file skips. Keep logs off JSON stdout.
- [x] `--render <directory>` saves a versioned `report.json` with revision, scope, case IDs, input and key fingerprints, confirmed grid, tolerances, probe version, Auto choice and full-precision scores for both strategies. Retain existing scoring rules and round only for display.
- [x] For each case save `geometry.json` with the scored grid-unit geometry and `input.png`, `key.png`, `floor-boundary.png` and `paired-edges.png`. Align extent, scale and legend; distinguish structural walls, object outlines, portals and lights. Compute the confirmed grid from source width and answer-key map size.
- [x] Keep renders inside the ignored benchmark area, including from a worktree. Protect existing references from overwrite. Document selection, output and safe reference creation.
- [x] Synthetic tests verify selector resolution, report and geometry round trips, alignment when key and source resolutions differ, and refusal to overwrite a reference. No licensed art required.

## Comments

**2026-12-19:** Implemented in `2eca894` with Astra code review fixes in `9ee5fd8` and `627aacd`. Verified at `627aacd`: 364 tests pass without art; clean core 01–05 renders (`benchmark\bt-verified-reference`, `benchmark\bt-verified-candidate`) each produced 59 PNGs (including 39 fog previews) and byte-identical `report.json` outputs.
