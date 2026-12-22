# 04: Join near-miss wall ends

**What to build:** Wall drafts in both strategies whose near-miss corners and T-junctions are joined without closing real gaps or distorting straight walls.

**Blocked by:** 03: Measure draft quality across strategies and maps.

**Status:** resolved

- [x] Join only dangling ends. End-to-end joins require mutual nearest candidates, a clear crossing angle, and both ends within reach; move them to the line crossing, not their midpoint.
- [x] Join a dangling end to another wall's side when its extension meets that side within reach; split the wall at the join.
- [x] Set reach to `min(0.75 × estimated wall thickness, 0.4 grid)`, falling back to the existing 0.15-grid weld tolerance when thickness is unavailable.
- [x] Run joins in both strategies before clipping, junction splitting, tracing and classification. Closed loops and gaps beyond reach remain untouched.
- [x] Snap joined nodes as units after joining; preserve axis-aligned walls and the Floor-boundary guarantee that walls never lie on the floor.
- [x] Synthetic API tests cover corner and T joins in both strategies, straightness after snapping, and preserved gaps. Direct geometry tests cover one-sided nearest candidates, near-parallel ends, a gap just beyond reach and unavailable thickness.
- [x] Record benchmark results per map and strategy before and after, and include a brief implementation comment linking the relevant research note. No third-party code is copied.

## Comments

**Isolated 04:** re-ran the [03 baseline](03-benchmark-detection-breakdowns.md#comments) at `decca23` → `decca23` + 04 only, before merging 06/07. `pwsh -File scripts\benchmark.ps1 --benchmark C:\Repos\Personal\enrich-uvtt\benchmark`, all seven maps, same answer keys and tolerances. Grid choices, lights and auto picks unchanged.

F = Floor boundary, P = Paired edges, `*` = auto. Ends = near misses; dent = maximum in grid units. Wall F1 = combined / structural / object outlines. Portals = matched / missed / extra.

| Map | Ends | Dent | Wall F1 | Portals |
|---|---|---|---|---|
| 01 F* | 26→6 | 0.338→0.302 | 1.000/0.996/0.074→1.000/1.000/0.004 | 11/0/2→11/0/0 |
| 01 P | 0→0 | 0→0 | 0.133/0/0.133→0.132/0/0.132 | 0/11/0→0/11/0 |
| 02 F | 19→0 | 0.172→0.147 | 0.766/0.766/0.013→0.773/0.782/0.020 | 3/3/1→3/3/2 |
| 02 P* | 20→12 | 0→0 | 0.901/0.918/0.307→0.903/0.938/0.224 | 0/6/4→1/5/2 |
| 03 F* | 48→0 | 0→0 | 0.937/0.929/0.126→0.952/0.970/0 | 0/0/0→0/0/0 |
| 03 P | 0→0 | 0→0 | 0/0/0→0/0/0 | 0/0/0→0/0/0 |
| 04 F | 16→16 | 0.220→0.151 | 0.004/0.002/0.009→0.012/0.013/0 | 1/4/4→1/4/8 |
| 04 P* | 0→0 | 0→0 | 0.570/0.203/0.502→0.570/0.203/0.502 | 0/5/0→0/5/0 |
| 05 F* | 20→14 | 0.125→0.125 | 0.619/0.649/0.164→0.618/0.635/0.053 | 0/0/5→0/0/4 |
| 05 P | 0→0 | 0→0 | 0.694/0.271/0.578→0.693/0.271/0.578 | 0/0/0→0/0/0 |
| x F* | 9→4 | 0.214→0.188 | 0.805/0.765/0.293→0.808/0.808/0 | 1/0/10→1/0/10 |
| x P | 0→0 | 0→0 | 0.653/0.079/0.625→0.651/0.079/0.625 | 0/1/0→0/1/0 |
| g F* | 33→1 | 0.354→0.177 | 0.648/0.658/0.040→0.651/0.651/0 | 8/1/9→8/1/10 |
| g P | 31→26 | 0→0 | 0.762/0.963/0.128→0.764/0.965/0.131 | 0/9/3→0/9/3 |

Near misses fell on both strategies (F 171→41, P 51→38); no dent increased. Combined F1 fell on 01 P, both 05 drafts and x P (0.001–0.002). Extra portals rose on 02 F, 04 F and g F. On 04 the raw inset ran along walkable map edges; letting it run outside until clipping removed that failure. Sampled cleaned walls and outlines touched no floor-mask pixels on any map.

**2026-12-14 review follow-up.** Open walls anchored at both ends can receive a T. Snapping no longer creates new crossings or joins distinct loops. Near misses fell on 05 Floor boundary (23→22) and g Paired edges (389→387); none increased. [All maps and both strategies](05-classify-walls-and-place-portals.md#2026-12-14-review-follow-up).

**2026-12-14:** Implemented in `4849976`; `84e4a24` fixed T joins on anchored walls and preserved gaps during snapping.
