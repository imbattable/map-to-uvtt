# Spec: Detection quality

Status: resolved

Source: [notes.md](./notes.md), the GM's detection problems on the five core maps, plus the [AutoWall review](./research/autowall-review.md) and the [structure-extraction research](./research/structure-extraction.md), sharpened in a grilling session. Vocabulary follows [GLOSSARY.md](../../GLOSSARY.md). Respects [ADR 0001: Python backend for detection](../../docs/adr/0001-python-backend-for-detection.md). Replaces research tickets [01](./issues/01-why-04-05-score-badly.md) and [02](./issues/02-wall-sections-detected-as-outlines.md). Note numbers (`#n`) refer to notes.md.

## Problem Statement

The GM reviews every draft before sign-off. On the five core maps, detection still leaves too much to redraw:

- Solid drawn walls come out as object outlines or broken pieces: 01 Weeping Crypt (#2.1, #2.2), 02 Sixth Facet with Paired edges (#2.4), and 03 Hollow Deeps (#2.6).
- Walls beside portals get dents, with points on the floor side of the drawn wall (#1, #2.3).
- Portals are missed, especially slim ones on 02 (#2.5), or overlap an outline (#2.2).
- On 04 Lake Tower the grid choices are 120, 300, 600 and 200 px. The real 100 px isn't offered, so the GM must type it (#2.7).
- 04 Lake Tower and 05 Bone Crypt drafts are unusable with either wall strategy (#2.7, #2.8). Painted texture turns into Paired-edges walls.

The benchmark can't show any of this:

- It scores structural walls and object outlines together.
- It runs only the auto-picked wall strategy.
- It ignores grid detection.
- It has no measure for dents or broken joins.

So a fix can't be shown to help or hurt. Today's combined wall F1 is 1.00 on 01, ~0.88–0.90 on 02, 0.94 on 03, ~0.54 on 04 and ~0.53 on 05. On 02, 0 of 6 portals are found.

## Solution

Measure first. Then fix detection in small, measured steps, using only the existing image libraries. Test one larger idea before building it.

- **Benchmark:** scores both wall strategies on every map and splits structural walls from object outlines. It reports portals, dents beside portals, near-miss wall ends and the grid choices offered.
- **Wall cleanup:** joins wall ends that nearly meet, then snaps each joined point as one unit. Corners close and walls stay straight in both strategies.
- **Object outlines:** only small closed loops become outlines. Every open wall piece stays a structural wall.
- **Portals:** found on the joined walls, and each cuts the nearest wall.
- **Paired edges:** drops edge pairs that clearly aren't a wall band, such as plank seams and painted texture.
- **Grid ranking:** stops harmonics crowding out the real grid size.
- **Grid-lattice experiment:** a throwaway test of whether edge evidence along the grid lattice separates walls from non-walls on 04 and 05. Only a pass leads to a follow-up spec.

## User Stories

### Measuring detection

1. As a developer, I want the benchmark to score every map with both wall strategies, so that a gain in one strategy can't hide a loss in the other.
2. As a developer, I want each map's auto-picked strategy marked, so that I can see whether the GM's default draft improved.
3. As a developer, I want today's combined wall score kept for the auto-picked strategy, with today's tolerances, so that new results compare with past ones.
4. As a developer, I want structural walls and object outlines scored separately against the answer-key walls, so that wall pieces misclassified as outlines show up as a number.
5. As a developer, I want the count and total length of structural walls and of object outlines per map and strategy, so that a shift between them is visible even though answer keys have no outlines.
6. As a developer, I want portals matched, missed and extra per map and strategy, so that I can see which strategy finds them.
7. As a developer, I want a dent measure beside portals, so that #1 can be compared before and after a change.
8. As a developer, I want a count of near-miss wall ends, so that broken corners are visible before and after joining.
9. As a developer, I want the grid choices detection offers for each map, and whether the answer-key grid is among them, so that grid ranking is checked on real maps.
10. As a developer, I want the benchmark to score the same draft the GM gets, so that its numbers can't drift from what the editor shows.
11. As a developer, I want a map with missing files reported as skipped, so that a partial run is never mistaken for a full one.
12. As a developer, I want all of this in both the results data and the printed report, so that runs can be compared by eye and by script.
13. As a developer, I want baseline results recorded before any detection change, so that every change is measured from the same start.
14. As a developer, I want each detection change to report benchmark results before and after, per map and strategy, so that regressions stay visible instead of hidden.

### Joining wall ends

15. As a GM, I want two wall ends that nearly meet at a corner joined at that corner, so that rooms close without me dragging points.
16. As a GM, I want a wall end that stops just short of another wall's side joined onto that side, so that partition walls connect (a T).
17. As a GM, I want joins in both wall strategies, so that switching strategy doesn't bring broken corners back.
18. As a GM, I want joined ends moved to where the two walls' lines cross, not to a point between the ends, so that corners stay square.
19. As a GM, I want an end joined only with its mutual nearest partner, so that a cluster of ends can't collapse into a tangle.
20. As a GM, I want the ends of near-parallel walls left to collinear merging, so that joining doesn't bend walls that run side by side.
21. As a GM, I want the join reach tied to the drawn wall thickness and capped at 0.4 grid, so that thin-walled maps aren't over-joined.
22. As a GM, I want today's small join reach kept when the wall thickness can't be estimated, so that an uncertain map doesn't get wild joins.
23. As a GM, I want gaps wider than the join reach left alone, so that doorways and other real gaps stay open for portals.
24. As a GM, I want closed loops such as pillars left untouched by joining, so that free-standing objects don't merge into nearby walls.
25. As a GM, I want each joined point snapped to the half grid as one unit, so that snapping can't skew a wall or split a joined corner.
26. As a GM, I want an axis-aligned wall to stay axis-aligned after snapping, so that straight walls stay straight.
27. As a GM, I want Floor boundary walls to stay off the floor after joining and snapping, so that fog still never leaks onto the floor.
28. As a GM, I want walls beside portals to stay straight and parallel, so that I don't fix dents by hand (#1).

### Object outlines

29. As a GM, I want only small closed loops (2 grid across or less) to become object outlines, so that pillars and furniture stay outlines.
30. As a GM, I want every open wall piece, even a short isolated one, to stay a structural wall, so that broken walls on 01, 02 and 03 come out as walls (#2.1, #2.4, #2.6).
31. As a GM, I want larger closed loops such as rooms to stay structural walls, so that the rule only touches small objects.
32. As a GM, I want walls classified after joining, so that pieces joined into a room count as part of it.
33. As a GM, I want to keep switching any line between structural wall and object outline in the wall popup, so that I can fix the rule's mistakes, such as an open furniture edge now coming out as a wall.

### Portals

34. As a GM, I want portals found on the joined walls, so that a doorway between two newly joined walls is found (#2.2, #2.5).
35. As a GM, I want a portal to cut the nearest suitable wall, not the first one found, so that on a thick wall drawn with two faces it cuts the face it lies on (#1).
36. As a GM, I want a portal with no suitable wall nearby to stay freestanding, as today, so that cutting doesn't invent walls.
37. As a GM, I want the wall on both sides of a cut to stay on one straight line, so that no dents appear beside doors (#1).
38. As a GM, I want portal size, rotation and closed state to behave as today, so that only placement changes.

### Texture in Paired edges

39. As a GM, I want Paired edges to ignore plank seams, rug borders and painted texture, so that floors don't sprout walls (#2.7, #2.8).
40. As a GM, I want an edge pair dropped only when it clearly isn't a wall band, so that real walls aren't lost.
41. As a GM, I want unclear pairs kept, so that doubtful walls reach my review instead of vanishing.
42. As a developer, I want wall recall reported next to precision for this change, so that fewer false walls can't hide lost real ones.

### Grid choices

43. As a GM, I want 100 px among the four grid choices on 04 Lake Tower, so that I pick it instead of typing it (#2.7).
44. As a GM, I want a size whose evidence comes from a smaller candidate's grid lines not to crowd that smaller size out, so that harmonics don't push out the real grid.
45. As a GM, I want maps whose answer-key grid is the top choice today to keep it on top, and every map that offers it to keep offering it, so that fixing 04 doesn't break the others.
46. As a GM, I want the detected size, runner-ups and "Other" field to work as today, so that the grid step doesn't change.

### Grid-lattice experiment

47. As a developer, I want a throwaway experiment that scores simple image evidence along every full- and half-grid edge strip against the answer-key walls, so that I learn whether a lattice approach could fix 04 and 05 before building it.
48. As a developer, I want the experiment to use the answer-key grid, so that grid ranking can't confound it.
49. As a developer, I want results per map and per feature, never pooled, so that a good map can't hide a bad one.
50. As a developer, I want a fixed pass mark (ROC-AUC ≥ 0.80 on both 04 and 05), so that the decision to build a lattice strategy rests on evidence.
51. As a developer, I want a pass to lead to a separate design decision, not production code, so that the experiment can't slip into the product.
52. As a GM, I want 03's curved walls kept on today's contour path whatever the experiment shows, so that caves aren't squared off.

### Dependencies and credit

53. As a developer, I want detection to keep using only OpenCV and numpy, so that the install stays small and the licence position simple.
54. As a developer, I want ideas taken only from permissively licensed sources, with no code copied, so that the tool can be shared freely.
55. As a developer, I want a one-line comment linking the research note wherever an idea is adapted, so that the source is credited and the reasoning is findable.

## Implementation Decisions

- **Modules touched:** draft detection behind the API, the benchmark, wall cleanup, portal detection, Paired-edges detection and grid detection, plus one throwaway experiment script.
- **One draft path.** The API and the benchmark share one draft-detection entry point.
  - In: the battlemat, its pixels-per-grid size and an optional wall strategy.
  - Out: structural walls, object outlines, portals, the auto-picked strategy and the strategy used.
  - The benchmark drops its own copy of the pipeline.
- **Benchmark.**
  - **Both strategies:** every benchmark map, core maps included, runs with both wall strategies, with the auto pick marked.
  - **Combined score kept:** the combined wall score (structural walls plus object outlines against answer-key walls) stays for the auto-picked strategy. So do its tolerances (walls 0.3, portals 0.75, lights 1.0 grid) and its report line.
  - **Added per map and strategy:**
    - structural-only and outline-only scores against the answer-key walls (outline length that lies on answer-key walls is misclassified wall)
    - the count and total length of structural walls and of object outlines
    - portal matches, misses and extras
    - the dent measure and the near-miss count
  - **Dent measure:** beside each draft portal, how far wall points stray from the straight line of the wall they belong to. It uses the draft alone, so answer-key placement offsets can't mask it.
  - **Near-miss count:** dangling wall ends within half a grid of another wall that aren't joined to it.
  - **Grid line:** grid detection runs on each map and reports the top size, the runner-ups, and whether the answer-key grid is among the four. Wall detection still runs on the answer-key grid.
  - **Unchanged:** lights are scored once per map, as today. Answer keys have no object outlines, and none are invented. Benchmark maps, answer keys and tolerances don't change.
  - **Output:** results come back as data per map and strategy and print as the report. A map with missing files is reported as skipped.
- **Joining wall ends (wall cleanup).**
  - **Where:** runs in both strategies, after collinear merging and before clipping to the map, junction splitting, tracing and classification, so every later step and portal detection sees the joins. It extends today's Floor-boundary-only corner weld to both strategies.
  - **Candidates:** dangling ends only (ends not shared with another wall), so closed loops are never touched.
  - **End to end:** two ends join when all three hold:
    - each is the other's nearest candidate
    - their walls cross at a clear angle (near-parallel ends stay with collinear merging)
    - both ends lie within the reach of the crossing point

    Both ends move to the crossing point, never to a midpoint.
  - **T:** an end with no partner joins another wall's side when its wall, extended within the reach, meets that side. It is extended onto the side, and that wall is split there.
  - **Reach:** min(0.75 × estimated wall thickness, 0.4 grid).
    - Paired edges already measures each edge pair's band width and passes it on as the thickness.
    - Without a reliable estimate (Floor boundary today), the reach stays at today's 0.15-grid weld tolerance.
- **Node snapping.**
  - Snapping to the half grid moves after joining and acts on nodes, not coordinates: every wall end at one node moves together, and an axis-aligned wall stays axis-aligned.
  - Floor boundary's guarantee that a wall never lies on the floor still holds; today's floor-crossing fallbacks still apply.
- **Object outlines.**
  - After joining, a connected group is an object outline only if its lines form a closed loop spanning at most 2 grid (today's span limit).
  - Every other group, including open pieces of any length, is structural. This replaces today's span-only rule.
- **Portals.**
  - Portal detection runs on the joined, classified structural walls.
  - When several walls could host a portal, it cuts the nearest one by perpendicular distance, not the first found.
  - Portal shapes, the GLOSSARY's cut/freestanding rule and the closed state stay as today.
  - The draft's record of which portal ends rest on wall ends is computed from the joined walls.
- **Paired-edge filter.** Each candidate pair is checked against two pieces of evidence:
  - **Polarity:** the two line-segment-detector edges must face each other as the two sides of one band, which is darker or lighter than both sides.
  - **Band contrast:** the band's Lab colour along its middle must differ from the colour just outside both edges.

  A pair is dropped only when the evidence clearly contradicts a wall; unclear pairs are kept for cleanup. Check the line detector's polarity sign convention on a synthetic image before relying on it.
- **Grid ranking.**
  - Candidates stay the sizes that tile the image exactly, 50 px or more. Only the ranking changes.
  - Up to four choices are still offered: the top size plus up to three runner-ups.
  - Ranking accounts for harmonics, so evidence a size shares with its multiples and divisors doesn't crowd out the true size.
- **Grid-lattice experiment.** A throwaway script outside production detection, run on the local benchmark set.
  - **Lattice:** the answer-key grid. Candidate edges are every full- and half-grid segment.
  - **Features per edge strip** (about 0.5 grid wide): mean darkness, Lab contrast between the two neighbouring cell interiors, edge energy, and local texture variation.
  - **Marking:** each edge is marked wall or not by overlap with answer-key walls. Portal gaps are excluded.
  - **Report:** ROC-AUC per map and per feature, plus the parameters and runtime.
  - **Pass mark:** one feature, or one combination fixed before looking at 04 and 05, reaches ROC-AUC ≥ 0.80 on 04 and on 05. 03 is outside the pass mark and keeps its contour path.
  - **Outcome:** a pass leads to a separate design decision. A fail is recorded, and the approach stops.
- **Dependencies.** opencv-python-headless and numpy only. No contrib modules, scikit-image, SciPy, learned models or third-party weights.
- **Credit.** Ideas come only from permissively licensed sources, and no code is copied. Where an idea is adapted, a one-line comment links the research note; no licence notice is needed.

## Testing Decisions

- **What tests check:** external behaviour only. That means the draft the GM gets (walls, outlines, portals, grid choices) and the benchmark's results, never internal structures or intermediate segments.
- **Main seam: the HTTP API on synthetic battlemats.** Tests draw a battlemat in code, post it to the detect, redetect-walls or grid call, and assert on the draft.
  - Prior art: the drawn void, walled and doored rooms in `tests\test_detect.py`, and the `gridded` images in `tests\test_grid.py`.
  - Cases:
    - a thick-walled L corner whose Paired-edges centrelines stop short comes back as one joined corner
    - a thick-walled T junction comes back joined
    - walls stay straight after snapping, with no skewed or split points
    - a short isolated open wall piece is a structural wall, a small pillar is an object outline, and a room is structural
    - a door bar on a thick wall cuts the nearest face, and the wall stays straight on both sides
    - a plank-textured floor gives no Paired-edges walls, while a real wall band on the same image is still found
    - a harmonic grid (faint lines every N px, heavier lines every 2N or 3N) offers N among the four choices
    - today's Floor boundary tests keep passing: walls hug the room, stay closed and never lie on curved floor, and the doored room gets its portal
- **Benchmark seam: the benchmark run and report on a synthetic case written to a temp folder.**
  - Prior art: `tests\test_benchmark.py`.
  - Cases:
    - both strategies present, with the auto pick marked
    - the combined score unchanged in meaning
    - the structural/outline split, counts and lengths
    - portals per strategy
    - the dent and near-miss numbers
    - the grid line
    - a skipped map, an empty draft, and a map with no portals
- **Fallback seam (existing): wall cleanup and portal detection called directly.**
  - Only for geometry edge cases a drawn image can't pin down: a one-sided nearest end, near-parallel ends, a gap just beyond the reach, no thickness estimate, and competing host walls.
  - Prior art: `tests\test_wall_cleanup.py` and `tests\test_portals.py`.
  - Existing tests there are updated where rules change; for example, the isolated short piece now stays structural.
  - The collinear-merge test that can't fail (`or True`) is changed to assert its real outcome.
- **Real maps.** The benchmark art is git-ignored, so CI tests use synthetic images only.
  - Each detection ticket records local benchmark results before and after in a comment.
  - 04's grid acceptance is checked by the benchmark's grid line.
- **Lattice experiment.** No tests; its per-map report is the evidence.

## Out of Scope

- AutoWall's editor ideas: the k-means colour picker, grid-overlay confirmation, and GM-picked void, wall or door colours.
- Learned edge models (DexiNed, TEED), OpenCV contrib filters (rolling guidance, L0, EDLines), scikit-image and SciPy, and any GPL, AGPL or non-commercial code or weights.
- Wall-band skeleton centrelines, and the black-hat/top-hat steps for thin walls and slim doors (research recommendations 5 and 6). These are follow-ups if the benchmark shows thin walls or slim doors are the main remaining loss.
- A production grid-lattice wall strategy. Only the experiment is in scope.
- Grid sizes that don't tile the image.
- Changing the benchmark maps, answer keys or tolerances, or adding outline answer keys.
- Editor changes, including the editor's portal joining (see Further Notes).
- Light detection.
- Tidying ADR 0001's stale mention of shapely and scikit-image.

## Further Notes

- **Notes items mapped to this spec:**
  - #1, #2.3: node snapping, nearest-wall portals, and the dent measure.
  - #2.1, #2.4, #2.6: joining and the outline rule.
  - #2.2, #2.5: portals on joined walls. Dedicated slim-door finding is out of scope.
  - #2.7: grid ranking, the paired-edge filter, and the lattice experiment.
  - #2.8: the paired-edge filter and the lattice experiment.
- **No score gain is promised.** 04 and 05 may stay unusable after the incremental fixes. The lattice experiment decides whether a structural approach is worth its own spec.
- **Dent cause unconfirmed.** Dents may also come from the editor's portal joining (`joinAtPortals`). If the dent measure shows straight drafts while the GM still sees dents, the editor is the next suspect.
- **Grid baseline,** measured while writing this spec, as answer key → offered choices:
  - 01: 70 → top 70.
  - 02: 150 → top 750, runner-ups 375, 150, 250.
  - 03: 70 → top 70.
  - 04: 100 → top 120, runner-ups 300, 600, 200.
  - 05: 70 → top 70.

  02's top choice is a harmonic too. It's reported, not required.
- **T join source.** The T join comes from research §5.1 ("extend-to-meet"). The earlier hand-written summary named only end-to-end joins.
- **Joining risk** from the research: in a synthetic run, a 1×1 table 0.3 grid from a wall merged into it at a 0.35-grid reach. Joining only dangling ends, only mutual nearest partners, and with a thickness-tied reach guards against this.
- **Glossary check.** The check rejects avoided terms in code, tests and scripts. So the experiment and new code say "answer key" (not ground truth or labels), "gap" or "portal" (not opening), and "point" (not vertex).
- **New term.** "Grid lattice" is new vocabulary, used only by the experiment. If the experiment passes, add it to GLOSSARY.md with `/domain-modeling`.
- **Tickets.** [Tickets 03–08](./issues/) were drafted before this spec. Revise them in place with `/to-tickets`:
  - The benchmark's grid line makes grid ranking depend on the benchmark ticket.
  - The lattice experiment is a throwaway prototype and isn't merged.

## Comments

**2026-12-14:** Tickets 03–08 resolved on `detection-quality`. At `84e4a24` (review fixes), 217 tests passed and [both strategies ran on all seven maps](./issues/05-classify-walls-and-place-portals.md#2026-12-14-review-follow-up).

[Grid ranking](./issues/07-rank-grid-candidates.md#comments) now offers the answer-key size on all seven maps, up from six at [baseline](./issues/03-benchmark-detection-breakdowns.md#comments). [Joining](./issues/04-join-wall-endpoints.md#comments) reduced near misses in isolation, but [classifying open pieces as walls](./issues/05-classify-walls-and-place-portals.md#comments) exposed more of them. Paired edges matched more portals but also reported more false positives. The [texture filter](./issues/06-filter-false-paired-edges.md#comments) alone showed no gain on 04 or 05. The [lattice experiment](./issues/08-test-grid-lattice-evidence.md#comments) passed; a production strategy remains a separate decision.
