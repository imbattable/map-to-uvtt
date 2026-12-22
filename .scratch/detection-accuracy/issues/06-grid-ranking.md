# 06: Rank the correct grid above half-scale alternatives

**What to build:** The GM sees the correct scale first even when repeated textures suggest a half-size grid, without losing genuine smaller grids or manual confirmation.

**Blocked by:** 01: Freeze reviewed baselines

**Status:** resolved

- [x] Start with synthetic ranking tests covering half-scale ambiguity and a genuine smaller grid. Use image evidence rather than always preferring the larger spacing.
- [x] Rank the correct scale first on 12/12 eligible exports: Cinder Sanctum at 70, both Izudin floors at 100, and both Tiny Maps layouts at 128 and 140 px with and without grids.
- [x] Preserve correct core first choices and keep all previously offered correct core scales available. Retain the 50 px automatic minimum and manual confirmation for both 16 px originals.
- [x] Record the first choice and alternatives per export against the frozen baseline. Do not infer grid accuracy from draft scores computed at confirmed scale.
- [x] Recheck integrated earlier gates and the spec's regression rules. If the ranking target is blocked, report the best result and examples without relaxing it.

## Comments

Independent pass on `8006375`: eligible first choices improved from 3/12 to
12/12. All five core rankings were unchanged, including Lake Tower's correct
100 px alternative. Both 16 px originals still require manual confirmation.
Full-resolution strokes protect drawn grids from doubling over alternating
tiles; all 12 grid tests passed, including the review counterexamples.

Local evidence: main checkout `benchmark\da-20261220\da06-thinlines\`
(`rankings.md`, `summary.md`, per-case reports and renders). All 19 comparisons
exited 0: 627 unchanged metrics, 364 passing probes, 131 pre-existing failures,
no regressions and 145 byte-identical PNGs. Existing portal and light misses
remain; this independent pass does not establish combined acceptance.
