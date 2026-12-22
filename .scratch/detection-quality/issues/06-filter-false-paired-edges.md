# 06: Filter false Paired-edges candidates

**What to build:** Paired-edges drafts that reject clear plank seams, rug borders and painted texture while retaining uncertain candidates and real walls.

**Blocked by:** 03: Measure draft quality across strategies and maps.

**Status:** resolved

- [x] Check candidate edge polarity and Lab contrast across the wall band; drop a pair only when evidence clearly contradicts a wall, and retain unclear pairs for cleanup.
- [x] Verify the line-segment-detector polarity convention on a synthetic image before using it.
- [x] Synthetic API tests cover a real wall band, plank-like texture, contradictory polarity, low-contrast evidence and ambiguous evidence.
- [x] Report benchmark results per map and strategy before and after, including wall recall beside precision so lost walls cannot be hidden by fewer false pairs.
- [x] Keep existing dependencies; include a brief implementation comment linking the relevant research note. No third-party code is copied.

## Comments

**Polarity check, before implementation.** Ran OpenCV 5.1.0's default line segment detector after the production blur (σ = 1) on synthetic horizontal, vertical and diagonal bands, grey 30 on 210 and the reverse. For all 12 long faces with unit direction `(ux, uy)`, sampling 3 px along `(uy, -ux)` gave 209–210; the opposite side gave 30–31. In image coordinates the first normal points towards the lighter side.

A blanket rejection of same-direction edges lost real walls (04 Paired edges recall fell from 0.651 to 0.425). Instead, require two clear lightness steps along that normal across most of the overlap. Also reject bands where the middle matches both exteriors in Lab, looking past individual narrow seams. Keep conflicting or incomplete evidence for cleanup.

**Isolated benchmark:** `decca23` (re-ran the [03 baseline](03-benchmark-detection-breakdowns.md#comments)) versus `decca23` + this filter only, before merging parallel changes. Ran `pwsh -File scripts\benchmark.ps1 --benchmark C:\Repos\Personal\enrich-uvtt\benchmark` both times. All seven maps, answer-key grids, unchanged tolerances. Combined walls (structural + object outlines) **precision / recall / F1** at 0.3 grid. Paired edges is automatic on 02 and 04, Floor boundary elsewhere.

| Map | Floor boundary before | Floor boundary after | Paired edges before | Paired edges after |
|---|---|---|---|---|
| 01-weeping-crypt | 1.000/1.000/1.000 | 1.000/1.000/1.000 | 0.492/0.077/0.133 | 0.503/0.077/0.134 |
| 02-sixth-facet | 0.689/0.863/0.766 | 0.689/0.863/0.766 | 0.820/0.999/0.901 | 0.820/0.999/0.901 |
| 03-hollow-deeps | 0.904/0.971/0.937 | 0.904/0.971/0.937 | 0.000/0.000/0.000 | 0.000/0.000/0.000 |
| 04-lake-tower | 0.003/0.014/0.004 | 0.003/0.014/0.004 | 0.506/0.651/0.570 | 0.506/0.651/0.570 |
| 05-bone-crypt | 0.542/0.723/0.619 | 0.542/0.723/0.619 | 0.802/0.611/0.694 | 0.802/0.611/0.694 |
| x-guard-room | 0.776/0.837/0.805 | 0.776/0.837/0.805 | 0.758/0.573/0.653 | 0.758/0.573/0.653 |
| g-candlelit-undercroft (generator) | 0.502/0.914/0.648 | 0.502/0.914/0.648 | 0.616/0.997/0.762 | 0.613/0.996/0.759 |

All automatic scores stayed unchanged; no measured gain on 04 or 05. Only these Paired-edges results changed:

- 01: all 43 lines are still object outlines; outline precision rose by 0.011 with no recall loss.
- Generator: combined precision fell 0.003 and recall 0.001. Structural walls went from 101 (315.3 grid) at 0.945/0.981/0.963 to 65 (287.0) at 0.952/0.956/0.954. Object outlines went from 240 (197.3) at 0.105/0.162/0.128 to 239 (201.7) at 0.147/0.201/0.170. Portals matched/missed/extra improved from 0/9/3 to 5/4/3; near-miss ends fell from 31 to 28.

**2026-12-14:** Implemented in `7a7f72b`. See [integrated results](05-classify-walls-and-place-portals.md#2026-12-14-review-follow-up) for both strategies after joining and classification.
