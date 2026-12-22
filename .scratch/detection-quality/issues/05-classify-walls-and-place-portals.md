# 05: Classify joined walls and place portals

**What to build:** Joined wall drafts where only small closed loops are object outlines, open wall pieces remain structural, and portals cut the nearest suitable structural wall.

**Blocked by:** 04: Join near-miss wall ends.

**Status:** resolved

- [x] Classify after joining: a connected group is an object outline only when it forms a closed loop spanning at most 2 grid; every other group is structural.
- [x] Detect portals on joined structural walls. When several walls are suitable hosts, cut the nearest by perpendicular distance rather than the first encountered.
- [x] Preserve existing portal geometry and free-standing behavior when no suitable wall is nearby; derive portal wall-end relationships from the joined walls.
- [x] Synthetic API tests cover a small closed loop, a larger closed loop, isolated and connected open pieces, a portal beside a joined corner, competing hosts, and a free-standing portal.
- [x] Record benchmark structural/outline and portal results per map and strategy before and after. Keep the existing ability to switch a line between structural wall and object outline.
- [x] Include brief implementation comments linking relevant research notes where ideas are adapted; no third-party code is copied.

## Comments

`e1468bf` → ticket 05 only. Ran `pwsh -File scripts\benchmark.ps1 --benchmark C:\Repos\Personal\enrich-uvtt\benchmark` before and after. All seven maps, no skips. F = Floor boundary, P = Paired edges, `*` = auto; unchanged values shown once. Structural and outline columns give count / length in grid / F1 against the same answer-key walls. Portals = matched / missed / extra. Ends = near misses; dent = maximum in grid.

| Map | Combined F1 | Structural | Object outlines | Portals | Ends | Dent |
|---|---|---|---|---|---|---|
| 01 F* | 1.000 | 7/307.8/1.000→8/308.0/1.000 | 1/0.2/0.004→0/0/0 | 11/0/0 | 6→8 | 0.302 |
| 01 P | 0.133→0.128 | 0/0/0→53/28.9/0.128 | 44/36.4/0.133→0/0/0 | 0/11/0→10/1/0 | 0→34 | 0 |
| 02 F | 0.773→0.775 | 12/141.1/0.782→9/143.0/0.784 | 1/4.1/0.020 | 3/3/2 | 0 | 0.147 |
| 02 P* | 0.903→0.899 | 15/92.4/0.938→43/114.7/0.899 | 27/23.6/0.224→0/0/0 | 1/5/2→4/2/6 | 12→42 | 0 |
| 03 F* | 0.952 | 3/211.6/0.970→5/219.4/0.952 | 2/7.8/0→0/0/0 | 0/0/0 | 0→4 | 0 |
| 03 P | 0 | 0/0/0→4/4.0/0 | 4/4.0/0→0/0/0 | 0/0/0 | 0→8 | 0 |
| 04 F | 0.012 | 34/270.2/0.013→36/277.0/0.012 | 9/25.0/0→4/19.1/0 | 1/4/8 | 16→26 | 0.151 |
| 04 P* | 0.570→0.572 | 1/5.5/0.203→71/56.5/0.572 | 69/51.6/0.502→0/0/0 | 0/5/0→1/4/4 | 0→87 | 0 |
| 05 F* | 0.618 | 23/233.3/0.635→26/238.5/0.642 | 10/21.4/0.053→6/16.6/0 | 0/0/4 | 14→23 | 0.125 |
| 05 P | 0.693 | 7/24.7/0.271→86/83.0/0.693 | 79/58.3/0.578→0/0/0 | 0/0/0→0/0/9 | 0→72 | 0 |
| x F* | 0.808→0.818 | 33/113.3/0.808→30/116.7/0.818 | 0/0/0 | 1/0/10 | 4 | 0.188 |
| x P | 0.651 | 1/3.3/0.079→56/52.7/0.651 | 55/49.4/0.625→0/0/0 | 0/1/0→1/0/17 | 0→59 | 0 |
| g F* | 0.651 | 12/522.5/0.651 | 0/0/0 | 8/1/10 | 1 | 0.177 |
| g P | 0.763 | 64/299.1/0.950→301/494.1/0.763 | 237/195.0/0.162→0/0/0 | 5/4/3→7/2/3 | 17→389 | 0 |

Paired edges found 6→23 of 32 portals, but extras rose 5→39 (02, 04, 05, x). Floor boundary portal scores and all dents were unchanged. Open pieces now count toward structural near misses (F 41→66, P 29→691). Combined F1 fell on 01 P and 02 P; structural F1 fell on 02 P, 03 F, 04 F and g P. On 02 P structural recall rose 0.943→0.992, but precision fell 0.933→0.823. Auto picks, grids and lights unchanged.

### 2026-12-14 review follow-up

Re-ran `pwsh -File scripts\benchmark.ps1 --benchmark C:\Repos\Personal\enrich-uvtt\benchmark --json` at `7d19a61` and after the review fixes. All seven maps, no skips. Each cell: combined F1 · structural/outline counts · portals matched/missed/extra · near-miss ends. `*` = auto; unchanged values shown once.

| Map | Floor boundary | Paired edges |
|---|---|---|
| 01 | 1.000 · 8/0 · 11/0/0 · 8 * | 0.128 · 53/0 · 10/1/0 · 34 |
| 02 | 0.775 · 9/1 · 3/3/2 · 0 | 0.899 · 43/0 · 4/2/6 · 42 * |
| 03 | 0.952 · 5/0 · 0/0/0 · 4 * | 0.000 · 4/0 · 0/0/0 · 8 |
| 04 | 0.012 · 36/4 · 1/4/8 · 26 | 0.572 · 71/0 · 1/4/4 · 87 * |
| 05 | 0.618 · 26/6 · 0/0/4 · 23→22 * | 0.693 · 86/0 · 0/0/9 · 72 |
| x | 0.818 · 30→29/0 · 1/0/10 · 4 * | 0.651 · 56/0 · 1/0/17 · 59 |
| g | 0.651 · 12/0 · 8/1/10 · 1 * | 0.763 · 301/0 · 7/2/3 · 389→387 |

No measured score regressions. On x Floor boundary, combined and structural precision rose 0.785→0.786 and length 116.7→116.8 grid. All other scores and lengths, dents, auto picks and lights were unchanged. [Grid choices](07-rank-grid-candidates.md#comments) stayed identical: all seven keys offered, six still first (01, 02, 03, 05, x, g), 04 still offers 100 px third (60, 120, 100, 200).

The new straight-run and end-cut cases are synthetic. Feeding HTTP drafts to the unchanged editor confirmed that a cut to either end stays hosted, only the original end is glued, and a one-door room draws one perimeter. For a genuine gap between two wall ends, detection still reports freestanding; the editor joins those ends and calls it hosted, with the same visible gap and both ends glued. Editor changes remain out of scope.

**2026-12-14:** Implemented in `7d19a61`; `84e4a24` kept portal cuts on straight runs and preserved the original wall ends for the editor.
