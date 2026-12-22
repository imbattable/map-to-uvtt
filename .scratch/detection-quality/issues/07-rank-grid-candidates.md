# 07: Rank grid candidates with harmonic awareness

**What to build:** Grid choices that account for shared evidence among multiples and divisors, so a harmonic does not crowd out the grid size the GM needs.

**Blocked by:** 03: Measure draft quality across strategies and maps.

**Status:** resolved

- [x] Keep the existing candidate sizes: exact divisors of the image dimensions, at least 50 px and no more than half the shorter image dimension.
- [x] Rank candidates with harmonic-aware evidence and offer the top size plus up to three runner-ups.
- [x] A synthetic harmonic regression test verifies that the fundamental size remains among the four choices.
- [x] Benchmark results report the top size and choices for every map. The real-map check verifies 04 offers 100 px, maps that currently rank their answer-key size first keep it first, and maps that currently offer it keep offering it.
- [x] Do not use benchmark art in CI or change manual grid correction, grid-choice UI behavior, benchmark maps, answer keys or tolerances.

## Comments

**07 vs. 03 (`decca23`).** Ran `pwsh -File scripts\benchmark.ps1 --benchmark <main checkout>\benchmark --json` before and after. All seven maps ran. Grid choices in px, top first. The last two columns show combined wall F1 (identical before and after).

| Map | Key | Before | After | Floor boundary | Paired edges |
|---|---:|---|---|---:|---:|
| 01-weeping-crypt | 70 | 70, 140, 700, 350 | 70, 140, 175, 350 | 1.000 | 0.133 |
| 02-sixth-facet | 150 | 750, 375, 150, 250 | 150, 750, 50, 75 | 0.766 | 0.901 |
| 03-hollow-deeps | 70 | 70, 140, 350, 700 | 70, 140, 350, 700 | 0.937 | 0.000 |
| 04-lake-tower | 100 | 120, 300, 600, 200 | 60, 120, 100, 200 | 0.004 | 0.570 |
| 05-bone-crypt | 70 | 70, 140 | 70, 140 | 0.619 | 0.694 |
| x-guard-room | 70 | 70, 350, 175, 50 | 70, 175, 350, 50 | 0.805 | 0.653 |
| g-candlelit-undercroft | 70 | 70, 140, 350, 700 | 70, 140, 350, 175 | 0.648 | 0.762 |

04 now offers 100 px third. All six previously offered keys remain, and all five first-place keys stay first. 02 moves from third to first. Comparing the JSON without `grid` showed no changes on any map, including every metric for both wall strategies, the auto pick and lights.

**2026-12-14:** Implemented in `05816ec`. The [integrated benchmark](05-classify-walls-and-place-portals.md#2026-12-14-review-follow-up) confirmed the same choices on all seven maps.
