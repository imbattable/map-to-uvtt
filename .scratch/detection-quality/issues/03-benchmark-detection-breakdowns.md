# 03: Measure draft quality across strategies and maps

**What to build:** A benchmark report that lets developers compare the draft the GM receives across wall strategies and maps, and see whether each detection change improves or regresses quality.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] API and benchmark use one shared draft-detection entry point.
- [x] Every benchmark map runs with both wall strategies; the auto-picked strategy is marked.
- [x] The existing combined wall score and tolerances keep their meaning. Lights remain scored once per map.
- [x] Per map and strategy, machine-readable results and the printed report include structural-only and outline-only scores against answer-key walls, counts and lengths by category, portal matches/misses/extras, the draft-only portal-adjacent dent measure, and near-miss wall-end count.
- [x] Each map reports the top grid size, runner-ups, and whether its answer-key grid is among the offered choices.
- [x] Missing map files are reported as skipped, never silently omitted.
- [x] Focused tests cover the report and results data on a synthetic map, including empty drafts and maps without portals.
- [x] Before detection changes, record baseline results for every map and strategy in a ticket comment; subsequent detection tickets record before-and-after results without changing maps, answer keys, or tolerances.

## Comments

**Baseline before detector changes** (detectors at `b8181b9`, all 7 maps, 14 drafts). `pwsh -File scripts\benchmark.ps1 --benchmark <main checkout>\benchmark` (add `--json` for data). All seven auto-picked summary lines match the previous report. Tolerances in grid units: walls 0.3, portals 0.75, lights 1.0.

Grid in px, top choice first. Portals and lights: matched/missed/extra; unscored lights show detections.

| Map | Key | Choices | Key offered | Lights |
|---|---:|---|---|---|
| 01-weeping-crypt | 70 | 70, 140, 700, 350 | yes | unscored (1) |
| 02-sixth-facet | 150 | 750, 375, 150, 250 | yes | 6/4/0 |
| 03-hollow-deeps | 70 | 70, 140, 350, 700 | yes | unscored (0) |
| 04-lake-tower | 100 | 120, 300, 600, 200 | no | 0/4/0 |
| 05-bone-crypt | 70 | 70, 140 | yes | 12/0/22 |
| x-guard-room | 70 | 70, 350, 175, 50 | yes | 4/0/6 |
| g-candlelit-undercroft | 70 | 70, 140, 350, 700 | yes | unscored (3) |

F = Floor boundary, P = Paired edges, `*` = auto. Scores are precision/recall/F1 against answer-key walls; structural and outline scores prefixed with count:length. Lengths and max portal-adjacent dent in grid units. Last column counts near-miss ends.

| Map | Combined | Structural | Object outlines | Portals | Dent | Ends |
|---|---|---|---|---|---:|---:|
| 01 F* | 1.000/1.000/1.000 | 25:301.5 1.000/0.991/0.996 | 15:6.5 1.000/0.038/0.074 | 11/0/2 | 0.338 | 26 |
| 01 P | 0.492/0.077/0.133 | 0:0.0 0.000/0.000/0.000 | 43:34.2 0.492/0.077/0.133 | 0/11/0 | 0.000 | 0 |
| 02 F | 0.689/0.863/0.766 | 23:145.0 0.689/0.863/0.766 | 4:1.9 0.696/0.006/0.013 | 3/3/1 | 0.172 | 19 |
| 02 P* | 0.820/0.999/0.901 | 19:83.0 0.943/0.895/0.918 | 31:29.0 0.487/0.224/0.307 | 0/6/4 | 0.000 | 20 |
| 03 F* | 0.904/0.971/0.937 | 35:200.8 0.933/0.925/0.929 | 12:19.0 0.608/0.070/0.126 | 0/0/0 | 0.000 | 48 |
| 03 P | 0.000/0.000/0.000 | 0:0.0 0.000/0.000/0.000 | 4:4.0 0.000/0.000/0.000 | 0/0/0 | 0.000 | 0 |
| 04 F | 0.003/0.014/0.004 | 33:172.8 0.001/0.004/0.002 | 143:177.0 0.009/0.010/0.009 | 1/4/4 | 0.220 | 16 |
| 04 P* | 0.506/0.651/0.570 | 1:5.5 1.000/0.113/0.203 | 69:51.6 0.457/0.556/0.502 | 0/5/0 | 0.000 | 0 |
| 05 F* | 0.542/0.723/0.619 | 25:191.1 0.641/0.657/0.649 | 51:64.5 0.261/0.119/0.164 | 0/0/5 | 0.125 | 20 |
| 05 P | 0.802/0.611/0.694 | 7:24.7 0.878/0.161/0.271 | 77:58.3 0.772/0.463/0.578 | 0/0/0 | 0.000 | 0 |
| x F* | 0.776/0.837/0.805 | 15:100.7 0.757/0.773/0.765 | 17:11.2 0.938/0.174/0.293 | 1/0/10 | 0.214 | 9 |
| x P | 0.758/0.573/0.653 | 1:3.3 1.000/0.041/0.079 | 55:48.7 0.743/0.539/0.625 | 0/1/0 | 0.000 | 0 |
| g F* | 0.502/0.914/0.648 | 32:497.7 0.517/0.907/0.658 | 26:23.2 0.207/0.022/0.040 | 8/1/9 | 0.354 | 33 |
| g P | 0.616/0.997/0.762 | 101:315.3 0.945/0.981/0.963 | 240:197.3 0.105/0.162/0.128 | 0/9/3 | 0.000 | 31 |

**2026-12-14 review follow-up.** A cut through a closed wall now counts the continuous stretch across its start once. The synthetic one-door room went from two structural walls to one; x Floor boundary went from 30 to 29. UVTT clipping preserves unchanged points exactly so rounding cannot split that perimeter after moving a door. The benchmark scores drawn walls, not the whole host needed to reconstruct an end cut. [Full before/after comparison](05-classify-walls-and-place-portals.md#2026-12-14-review-follow-up).

**2026-12-14:** Implemented in `0e17444`; `84e4a24` corrected how the benchmark counts and scores walls cut by portals.
