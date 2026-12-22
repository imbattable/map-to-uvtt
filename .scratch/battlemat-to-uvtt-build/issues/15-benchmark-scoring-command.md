# 15: Benchmark scoring command

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** A developer runs one dev command on Windows that runs the production detectors on the benchmark set and scores each draft against its answer key, to catch detection regressions. It replaces the throwaway scoring harness on the `prototype/detection-bake-off` branch.

**Blocked by:** 02 (Detect and confirm the grid), 03 (Wall detection and Walls review), 07 (Detect and export portals), 09 (Detect and export lights).

**Status:** resolved

- [ ] The command reads the maps listed in [benchmark/manifest.md](../../../benchmark/manifest.md) and their `answer-key.uvtt` / `.dd2vtt` keys from the local, git-ignored `benchmark/` folder
- [ ] It runs detection on the answer key's grid, using the door-stamped `*-doors.webp` images for the two Zeitgeist maps
- [ ] It reports wall F1 at 0.3 grid tolerance (at least 0.12 grid for the Zeitgeist maps), portal matches, and light matches on position; lights only where the key has them
- [ ] The generator group (Candlelit Undercroft) is reported separately from the core and extra maps
- [ ] The results are comparable to the bake-off numbers (e.g. Weeping Crypt wall F1 1.00, 11/11 portals); any big drop is investigated before closing
- [ ] It is documented as Windows-only, and benchmark art never enters git

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
