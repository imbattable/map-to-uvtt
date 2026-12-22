# 08: Verify combined detector accuracy

**What to build:** A reproducible decision on whether the combined draft improves portals, grid ranking and lights without sacrificing gameplay or earlier gains.

**Blocked by:** 05: Verify the complete portal pass; 06: Rank the correct grid above half-scale alternatives; 07: Reject decorative highlights without losing real lights

**Status:** resolved

- [x] Run the synthetic regression suite without licensed art. Recheck all 19 cases on the same combined revision against unchanged references and reviewed probes. Missing, skipped or incompatible evidence is incomplete.
- [x] Verify all three passes' per-case targets together, including explicit grid and light checks and selected Auto door operation. Do not average away failures.
- [x] Compare both wall strategies and Auto at full precision on core under the existing reviewed-exception rules. Report both strategies on candidates and enforce Auto targets and no new Auto probe failures. No exception waives a hard target.
- [x] Use repository review routing to inspect inputs, keys, both drafts and available fog previews alongside scores. Separate existing failures from regressions and verified operation from visual risks.
- [x] Record commands, exit codes, render locations, before/after results and residual risks locally. Separate core, extra and generator results and identify repeated exports. Keep assets and local evidence out of Git.
- [x] Declare completion only if every gate passes. Otherwise report the best measured result and specific blockers without promoting a failed candidate or changing references.

## Comments

Clean `c3630ed` vs `8db5e5d`: 277 synthetic tests passed. All 19 Auto
drafts met portal targets (111 matches, no misses or extras); all 37
sampled crossings operated. Eligible grids improved from 3/12 to 12/12.
All 15 scored light cases met targets; four unscored. No new probe
failures. Weeping lower SW enclosure and Sixth hall sight and visibility
still fail on Auto.

Core: 22 metrics improved, 143 held. Comparison exit 1 reflects ten
candidate wall regressions across four exports: Cinder dents, Izudin
ground precision and basement near misses. No exceptions or promotions.
All 145 PNGs (including 23 fog viewpoints) and 19 geometry files matched
the independently reviewed `da05-integrated` byte for byte. Local evidence:
`benchmark\da-20261220\da08-combined\review.md` in the main checkout.
