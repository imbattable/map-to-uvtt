# AutoWall (ThreeHats/auto-wall): what it can teach enrich-uvtt about detection quality

## Executive summary

[ThreeHats/auto-wall](https://github.com/ThreeHats/auto-wall) is MIT-licensed, so learning from it and re-implementing its ideas carries no obligation. Copying code would require keeping its copyright notice[^1]. Its detection is mostly a set of anti-patterns, but four of its ideas transfer:
- a thin-structure "mask minus opening" trick;
- k-means colour picking;
- tolerance-based endpoint joining, done differently from AutoWall;
- a grid overlay the user checks by eye.

AutoWall itself does very little detection:
- **Walls:** Canny or colour masks are traced as filled-region contours. A thick wall therefore always comes out as an outline of both faces, the same failure enrich-uvtt has[^4][^5][^7].
- **Doors:** there is no automatic door detection; portals are drawn by hand[^19][^20].
- **Grid:** there is no grid detection; the grid size is typed in (default 70 px)[^19][^30].

The ideas that would most help enrich-uvtt's problems (notes #1–#2) are mostly not in AutoWall itself:
- **Fix enrich-uvtt's joining step (biggest win).** It joins wall pieces only when their endpoints are *exactly* equal. Joining dangling ends with a tolerance first ("extend-to-meet") would fix most "wall → object outline" misclassifications and the portals they hide[^40][^41].
- **Centreline extraction.** A real centreline step, as in the derivative [DimitroffVodka/foundry-auto-wall](https://github.com/DimitroffVodka/foundry-auto-wall), suits thick walls in Floor boundary mode[^61][^63].
- **Grid detection.** For the 100-vs-120 px grid problem, [MrPrimate/auto-grid](https://github.com/MrPrimate/auto-grid) is the better reference[^70].

Your earlier prior-art note blurred ThreeHats AutoWall and foundry-auto-wall together. Only the latter has a centreline mode[^54].

---

## 1. Ethics and licensing

**The clone is outside your repo.** It lives at `C:\Repos\Personal\auto-wall`, commit `c11b8fa7ad5923d742722a063b3d4385f68527d8`, so none of its code is in enrich-uvtt.

| Item | Licence | What it means for you |
|---|---|---|
| ThreeHats/auto-wall code | MIT, "Copyright (c) 2025 ThreeHats"[^1][^2] | Ideas and algorithms are free to use. If you copy or closely translate code, keep the notice. There is no copyleft and no patent statement. |
| AutoWall sample map `data/input/CavernPitPublic-785x1024.jpg`, SVG icons, branding | No attribution or licence in the repo | Don't reuse any of these, and don't copy them into `benchmark/`. |
| DimitroffVodka/foundry-auto-wall | MIT, with two copyright lines: ThreeHats 2025 and DimitroffVodka 2026[^60] | Copying code means keeping both lines. Zhang-Suen, Douglas-Peucker and spur pruning are standard published algorithms, so re-implementing them needs no attribution. |
| MrPrimate/auto-grid | MIT[^71] | Same as above. |
| rembg (the background-removal library AutoWall uses) | MIT[^83] | The models carry their own licences, listed in the next rows. |
| BRIA RMBG-2.0 (AutoWall's default model) | CC BY-NC 4.0, gated[^80] | Personal use only; it blocks commercial distribution. |
| BiRefNet / U²-Net / IS-Net | MIT / Apache-2.0 (code)[^81][^82] | Safer choices if you ever distribute. Training-data terms for some weights were not audited. |

**Working practice:**
- Describe each idea in your own words in the research notes.
- Implement from those notes, not from AutoWall's files.
- Credit the source in an ADR or a code comment where an idea came from.
- AutoWall's PyQt6 dependency is GPLv3/commercial. That affects AutoWall's own binaries, not your learning from it.

**Correction to your prior research:** `.scratch/battlemat-to-uvtt/research/detection-approaches.md` correctly gives the centreline mode to foundry-auto-wall. Later summaries merged the two tools. ThreeHats AutoWall has no skeleton, medial-axis or distance-transform code, now or anywhere in its 187-commit history[^54][^18].

---

## 2. AutoWall architecture

AutoWall is a Python GUI (PyQt6, OpenCV, numpy, scikit-learn, rembg/onnxruntime) and the only practical entry point. The one headless script is a demo. Detection runs as a live preview: results are cached and slider changes are debounced at 250 ms.

```mermaid
graph TD
  A[Load image<br/>alpha onto white] --> B[Downscale longest side to 1500 px<br/>INTER_AREA]
  B --> C{Optional preprocessing}
  C -->|rembg/ONNX| C1[Background composited onto white]
  C -->|hatching| C2[Colour mask minus OPEN<br/>thin strokes repainted grey]
  C1 --> D
  C2 --> D
  C --> D{Mode}
  D -->|edge, default| E[Grey, Gaussian blur, Canny<br/>findContours CCOMP<br/>dilate 3x3, connected components]
  D -->|colour| F[RGB distance per picked colour, OR'd<br/>close 3x3 x2, open 3x3 x1<br/>findContours CCOMP]
  E --> G[Area filter<br/>hierarchy ignored]
  F --> G
  G --> H[Optional merge_contours<br/>dilate only, re-contour]
  H --> I[Manual: delete, thin by erosion,<br/>paint mask, draw doors]
  I --> J[Export: approxPolyDP, split long edges<br/>grid snap, endpoint cluster-mean<br/>collinear merge]
  J --> K[UVTT 0.3: line_of_sight segments<br/>portals from manual drawing only]
```

The stages map to code as follows:
- **Edge and colour branches:** `detect_walls`[^4]. Both trace contours with OpenCV's `RETR_CCOMP` mode[^5][^6]. `process_contours_with_hierarchy` keeps both outer and hole contours and never uses the hierarchy it is given[^7].
- **Colour matching:** Euclidean distance in raw BGR, with a stricter threshold for dark target colours and extra rules for near-black[^8].
- **Contour merge:** dilates and never erodes, so shapes grow outward[^9].
- **Export:** `contours_to_foundry_walls` simplifies, splits and snaps, then calls `ensure_wall_connectivity`, which runs `merge_nearby_points` and `merge_collinear_walls`[^13][^17][^14][^15][^16].
- **Defaults:** export point-merge 25 px, angle tolerance 1°, maximum gap 10 px, simplification 0.0005 × perimeter[^24]. Edge-mode UI defaults are Canny 255/106; OpenCV swaps the pair, so only strong edges are kept[^23].
- **Quality evaluation:** none. The tests are two smoke tests, CI doesn't run them, and there is no ground truth[^26].

---

## 3. enrich-uvtt pipeline today, with where each idea would go

```mermaid
graph TD
  G[detect_grid<br/>exact divisors >= 50, autocorrelation, top 4] --> P[pick_strategy<br/>border LAB spread < 2]
  P -->|floor-boundary| FB[_floor_mask at 24 ppg<br/>blur 1.5, 7 px open/close<br/>INSET 0.05]
  P -->|paired-edges| PE[LSD at 40 ppg<br/>parallel edges 0.1-0.5 apart, midline]
  FB --> MC[merge_collinear + _snap 0.5/0.15<br/>_weld_corners: floor mode only]
  PE --> MC
  MC --> X[NEW: extend-to-meet on dangling ends<br/>then snap nodes as units]:::new
  X --> CL[_clip, _split_at_touching_nodes, _trace]
  CL --> CO[_components<br/>exact-equal endpoints only]
  CO --> CS{span <= 2.0?}
  CS -->|yes| OL[object outline]
  CS -->|no| ST[structural]
  ST --> PO[detect_portals<br/>wood bars + gaps 0.6-1.6<br/>first host cut]
  OL -. invisible .-> PO
  FB -.-> SK[NEW option: wall-band skeleton<br/>for thick walls]:::new
  PE -.-> BC[NEW: band colour-contrast check]:::new
  FB -.-> TH[NEW: thin-wall black-hat side channel]:::new
  classDef new fill:#e6f4ea,stroke:#2e7d32
```

Current behaviour behind the diagram:
- **Joining:** `_components` joins pieces only on exactly equal points. A component whose span is at most 2.0 grid becomes an "object outline"[^40].
- **Corner welding:** `_weld_corners` runs only when `blocked` is set, i.e. only in Floor boundary mode[^41].
- **Portals:** `detect_portals` sees structural walls only[^49].
- **Benchmark blind spots:** it scores structural walls and outlines together, uses only the auto-picked strategy, and uses a 0.3-grid tolerance. That makes outline misclassification and dents invisible in the F1 score[^51].

---

## 4. The problems in your notes, mapped to AutoWall evidence

| Notes item | What AutoWall does | Transferable idea | Source of idea |
|---|---|---|---|
| #2.1–2.6: wall sections become object outlines | Same symptom: outline-of-both-faces contours, fixed by a manual Thin tool and a blunt 25 px endpoint merge[^18][^14] | Tolerance-based joining of dangling ends to line intersections, never to means (§5.1) | AutoWall's endpoint merging, done better |
| #2.2, 2.5: missed portals next to outlines | Nothing; portals are manual only[^20] | Join walls before classifying them, or let portal finders see open outlines (§5.1, §5.5) | Inference |
| #2.5: slim portals | Nothing | Top-hat on the door-colour mask; black-hat on the wall mask for gaps under 0.6 grid (§5.3) | AutoWall's hatching trick[^10] |
| #1: dents next to portals | Doors are free lines laid over intact walls; no reconciliation[^20] | Snap node clusters as units after joining; extend centreline ends by half the wall thickness; cut the nearest host wall, not the first match (§5.2, §5.6) | foundry-auto-wall centreline, plus inference |
| Thick walls as two faces (Floor boundary) | Two faces, by design[^7] | Skeletonise the wall band, using a crossing-number junction test (§5.6) | foundry-auto-wall[^61] |
| #2.7–2.8: maps 04/05 unusable | Relies on user-picked colours and presets[^11][^25] | User-picked void/wall/door colours via `cv2.kmeans`; a band colour-contrast check on paired edges (§5.4) | AutoWall k-means; the contrast check is inference |
| #2.7: grid 100 vs 120 px | User types the size; the overlay checks it[^30]. Issue #9 was a 100 px map exported as 72 px[^27] | Harmonic-aware template scan, ×2/÷2 candidates, overlay confirmation (§5.7) | AutoGrid[^70]; AutoWall's overlay |

---

## 5. Component deep-dives and transferable ideas

### 5.1 Endpoint joining and connectivity (highest impact)

**AutoWall** (read from code):
- `merge_nearby_points` builds star-shaped clusters from seed points in input order. It moves every point within `merge_distance` of the seed (default 25 px) to the cluster mean. The result depends on input order, and the mean drags corners off both lines[^14].
- `merge_collinear_walls` groups walls by `round(angle, 2)`, so its `angle_tolerance` setting has almost no effect (about 0.005°). It checks no perpendicular offset and merges a pair as the chord between its two farthest endpoints[^15].
- Grid snapping rounds each endpoint on its own, with no tolerance, *before* points are clustered[^16][^13].

**enrich-uvtt today:**
- `_components` joins only on exactly equal points[^40].
- `_snap` rounds each coordinate to the 0.5 step only when it is within 0.15[^42].
- `_weld_corners` needs ends within 0.15 and exactly axis-aligned, and runs only in floor mode[^41].
- `merge_collinear` is already better than AutoWall's version: 5° angle tolerance, 0.25 perpendicular check, 0.35 gap, fitted fusion[^43].

**Why the outlines appear (geometry):**
- In paired-edges mode, each centreline ends about half the wall thickness (t/2) short of the corner[^44].
- The two ends at an L corner are therefore about 0.71·t apart. At t ≥ 0.21 grid this exceeds the 0.15 weld/snap tolerance, so the pieces stay unjoined.
- Short unjoined pieces then become outlines.

**Synthetic runs by a research agent** (in memory; not on the benchmark art):
- An L made of two ~1.3-grid pieces with ends 0.28 apart came out as two outlines.
- Ends at x = 2.14 and 2.16 snapped to 2.0 and 2.16. The pair split.
- Raw y = 3.16 and 3.14 became a line from y 3.16 to y 3.0, a skew caused by per-coordinate snapping.

**Idea: extend-to-meet, an improved form of AutoWall's endpoint merging.**
1. Candidates are dangling ends only (degree 1 in the exact-equality graph), so closed loops such as pillars are never touched.
2. Join an end when the two lines' intersection lies within τ along each segment's own direction. For a T, extend onto the other segment's body.
3. Pair ends one-to-one (mutual nearest), not transitively.
4. Move ends to the line intersection, never to a mean.
5. Place the step after `merge_collinear` and before `_clip` / `_split_at_touching_nodes`, so T-splitting, tracing and `_components` all inherit the new joins.
6. Set τ ≈ 0.75 × wall thickness, capped near 0.4 grid. `paired_edges` already measures thickness but doesn't pass it on[^44].

**Idea: snap nodes, not coordinates.** Cluster and join first, then snap each node as one unit, choosing axis alignment per segment. This is the reverse of AutoWall's order, and it fixes the straddle and skew cases above.

**Risks:**
- A 1×1 table 0.3 grid from a wall merged into the wall at τ = 0.35 (synthetic).
- Mitigations: dangling ends only; perpendicular or collinear joins only; prefer joins that close a loop.

### 5.2 What counts as an object outline

**Idea (inference):** keep "object outline" for closed loops and isolated small pieces. Open short pieces attached near other walls would stay structural.
- This would change `tests/test_wall_cleanup.py:26-30`.
- That file also has a test that cannot fail (`or True` at :20)[^52].

### 5.3 Thin-structure extraction (AutoWall's hatching trick, generalised)

**AutoWall:** `remove_hatching_lines` builds a colour mask and opens it with an ellipse about 2 × the maximum stroke width. Subtracting the opened mask from the original leaves only strokes thinner than the kernel, which are then repainted grey in the image[^10]. This is a top-hat on a binary mask. It was added in commit 3d1dab3[^29].
- **Weakness:** the base colour mask has already been closed 3×3 twice[^8], so dense hatching is fused before the trick runs.

**Transfers** (all inference, built from the OpenCV `MORPH_TOPHAT` and `MORPH_BLACKHAT` primitives[^90]):

1. **Keep thin walls the 7 px close destroys.**
   - The problem: `_floor_mask` opens and closes with a 7 px ellipse at 24 ppg (0.29 grid). A 0.2-grid wall is 4.8 px, so it vanishes (confirmed synthetically)[^45].
   - The fix: compute `close(floor) − floor` before the close. Keep components that are long, elongated and have floor on both sides, and clear them from `floor`.
   - Build the `_floor_crossing` check from the cut mask.
2. **Clean the image before LSD in `paired_edges`.** Take a black-hat with a kernel of 3 px or less at 40 ppg, then inpaint (`cv2.inpaint` with TELEA[^92]) rather than repainting flat grey. This removes plank seams and grid lines.
3. **Slim and fused doors.**
   - `_wood_portals` uses a 2×2 open and external contours. A door touching a brown floor or table merges into one blob and fails the shape rules[^48].
   - Fix: take `wood − open(wood, ~0.45 grid)` so thin bars survive.
   - Gaps narrower than `GAP_MIN` = 0.6: take a black-hat of the wall mask.

**Anti-pattern:** AutoWall's final 3×3 open is pixel-sized and harmless. enrich-uvtt's grid-relative 7 px open/close throws away information for good. Keep base-mask morphology at noise scale and run the large operations as explicit, classified steps.

### 5.4 Colour picking and colour checks

**AutoWall:** the user drags a rectangle and sklearn `KMeans` picks K colours (default 3). If the rectangle holds fewer unique colours than K, it uses them exactly, which suits pixel art. Each picked colour starts at threshold 0, meaning exact match[^11]. Matching is BGR Euclidean distance[^8].

**Transfers** (inference):
- **Optional user-picked void colours in `_floor_mask`.** Use the minimum Lab distance to the picked colours instead of the border median[^45]. Choose Floor boundary whenever a void colour is given, bypassing `pick_strategy`[^47].
  - Use `cv2.kmeans` with `KMEANS_PP_CENTERS`[^91]; sklearn isn't a dependency[^53].
  - Keep the exact-palette shortcut for map 05 (pixel art).
- **Picked wall and door colours.** These would drive a wall mask for map 04 (outdoor, no void) and non-brown doors.
- **Band colour-contrast check in `paired_edges`** (enrich-uvtt's own idea; AutoWall has nothing like it). Sample Lab along the band's midline and just outside each edge. Accept the pair only if the band differs from *both* sides, or matches a picked wall colour. Planks and stone courses fail this test[^44].

### 5.5 Portals

AutoWall offers no algorithm here:
- Doors are drawn by hand and stored as `closed: True, freestanding: False`, in grid units, with no snapping to walls[^20].
- `portals` is empty at generation time[^19].
- The README claims door detection, but no door detection exists in the code[^3].

Ideas for enrich-uvtt (inference):
- Run portal detection *after* extend-to-meet, so flanking pieces are structural.
- Alternatively, pass open outlines to `_gap_portals` and `_wood_portals`[^49].
- In `_snap_and_cut`, choose the *nearest* parallel host rather than the first. `HOST_PERP_TOL` = 0.35 lets either face of a thick wall host the portal[^48].

### 5.6 Centrelines for thick walls (from foundry-auto-wall, not AutoWall)

**foundry-auto-wall's pipeline:** single-colour RGB mask → 5×5 close / 3×3 open → optional "Wall Fill" close → downscale to at most 2000 px (block-OR) → Zhang-Suen thinning → spur pruning (fixed px, 4 passes) → junction clusters collapsed to centroids → trace → Douglas-Peucker → weld → collinear merge with `maxGap`[^64][^61][^62][^63][^65].
- **Author's caveat:** blobby caves skeletonise into branches[^66].

**Findings from running its real JS on synthetic bands:**
- Corners, T and X junctions land within about 1 px of the true centreline.
- Free ends stop t/2 short of the band end.
- Sloped walls can vanish. Its "three or more neighbours" junction test fires on diagonal staircase pixels, and the 24 px weld then removes the fragments. At 10° and 30° with 8 px bands, no walls came out.

**For enrich-uvtt** (inference unless marked):
- **Implementation.** A numpy Zhang-Suen is about 25 lines and took 0.51 s on a 960×720 map (verified). `cv2.ximgproc` and scikit-image are absent; ADR 0001 names skimage, but `pyproject.toml` doesn't include it[^53].
- **Junction test.** Use crossing-number junctions (three or more 0→1 transitions around the pixel ring). On 10–40° lines this gave 0 false junctions, against 18–30 for the neighbour-count test (verified).
- **Where to apply it.** Only to the wall band in Floor boundary mode, and only where the band is thicker than about 0.35 grid. Thinner walls already come out as one merged line.
- **Free ends.** Extend each free end along its tangent by the distance-transform value at that pixel, i.e. half the local thickness.
- **Portals.**
  - A skeleton breaks cleanly at a door, but the measured gap is the true gap plus the wall thickness. A 1-grid door in a 1-grid wall measures 2.04, which `_gap_portals` (0.6–1.6) rejects (verified numbers). Extend the ends before testing the gap.
  - Never close door-sized gaps before portal detection; foundry-auto-wall's `maxGap` does exactly that[^65].
- **Risk.** Ragged, textured edges cause spurs and breaks. With 1.5 px of jitter at 24 ppg, only 5 of 24 bands 0.33 grid thick stayed connected (verified, synthetic). Consider thinning at a higher working resolution.

### 5.7 Grid

**AutoWall:**
- There is no detection. The user types the overlay size (default 70) and checks it against a 1 px overlay; the overlay size becomes `pixels_per_grid`[^30][^19].
- Light positions hard-code 70 px (inference: they mis-scale for other grids).

**enrich-uvtt** (`grid.py`)[^50]:
- Candidates are only integers of at least 50 that divide both width and height exactly.
- Each candidate is scored by mean autocorrelation at multiples of its size.
- The pick is the smallest size scoring at least 0.8 × the best, and the UI shows the top 4.
- Inferred effect: for a 3600×3000 image, 100 is a candidate but can rank below 120 and 60. If the dimensions aren't multiples of 100, 100 is never offered.

**Ideas from AutoGrid** (MIT):
- A template scan that checks whether lines appear at every multiple of a period, which beats ×2 and ½ harmonics[^70].
- Explicit ×2 and ÷2 candidates, plus a user-drawn 3×3 box as a hint[^72].
- Tile consensus is only a fallback that needs a prior[^71].

**From AutoWall:** keep the overlay-confirmation workflow.

### 5.8 Working resolution and background removal (low priority)

**Resolution:**
- AutoWall caps the longest side at an absolute 1500 px and truncates contours back to int32[^12]. Thin features therefore vanish depending on image size, and each vertex gains up to about 4 px of error on a 6000 px map (inference).
- enrich-uvtt's grid-relative 24/40 ppg is the better design. Nothing to borrow.

**Background removal:**
- AutoWall runs rembg, composites the result onto white, then colour-matches white ("Remove bg" preset)[^21][^22].
- As a void prior for maps without a uniform border it is untested. It is risky on full-bleed painted maps, because the matte is min-max normalised and the models are trained mostly on photos.
- It would add onnxruntime and a 0.2–1 GB model.
- If you try it, use BiRefNet (MIT) rather than BRIA (non-commercial)[^80][^81].

---

## 6. AutoWall anti-patterns to avoid

| Anti-pattern | Where |
|---|---|
| `RETR_CCOMP` with hole contours kept, so a band becomes a ring of two outlines | [^5][^7] |
| Hierarchy passed in but ignored | [^7] |
| Dilate-only contour merge, so boundaries drift outward | [^9] |
| Endpoint clustering that moves points to the cluster mean, depends on input order, and is not transitive | [^14] |
| Angle grouping by `round(angle, 2)`, which makes the tolerance setting dead | [^15] |
| Collinear merge with no perpendicular-offset check | [^15] |
| Grid snap before clustering, with no tolerance | [^13][^16] |
| Absolute working-size cap plus int32 truncation | [^12] |
| Closing door-sized gaps (foundry-auto-wall `maxGap`) before portal detection | [^65] |
| Neighbour-count junction test on skeletons (foundry-auto-wall) | [^63] |
| No evaluation harness; defaults hand-tuned over a few days in April 2025 and barely changed since | [^26][^28] |

---

## 7. Ranked recommendations

| # | Change | Notes items | Insertion point | Confidence |
|---|---|---|---|---|
| 1 | Extend-to-meet on dangling ends, in both modes, with τ scaled to wall thickness | #2.1–2.6, missed portals | `wall_cleanup.clean_walls`, after `merge_collinear`[^40][^43] | High (code plus synthetic runs) |
| 2 | Snap nodes as units after joining; per-segment axis choice | #1 dents, splits | `wall_cleanup._snap` / `merge_collinear`[^42] | High for the skew and straddle cases (synthetic) |
| 3 | Outlines only for closed or isolated loops | #2 | `clean_walls` classification[^40] | Medium (inference) |
| 4 | Portals after joining; nearest host, not first | #1, #2.2, #2.5 | `app.detect_wall_layers`, `portals._snap_and_cut`[^49][^48] | Medium |
| 5 | Wall-band skeleton for thick walls (crossing-number junctions, free ends extended by distance transform) | #1 and two-faces | `wall_detect._floor_walls`[^46] | Medium (synthetic only) |
| 6 | Black-hat side channel for thin walls; top-hat to separate doors from brown blobs | thin walls, #2.5 | `_floor_mask`, `_wood_portals`[^45][^48] | Medium–low |
| 7 | Band colour-contrast check on paired edges | #2.7–2.8 | `paired_edges`[^44] | Low–medium (untested) |
| 8 | User-picked void, wall and door colours (`cv2.kmeans`) | #2.7–2.8, non-brown doors | `_floor_mask`, `pick_strategy`, UI[^45][^47] | Medium |
| 9 | Harmonic-aware grid scoring, ×2/÷2 candidates, candidates that aren't exact divisors | #2.7 | `grid.detect_grid`[^50] | Medium (from AutoGrid) |
| 10 | Benchmark: score structural and outlines separately, run both strategies, tighter tolerance or a dent metric, fixtures with near-miss ends, remove the `or True` | all | `benchmark.run_case`, tests[^51][^52] | High (needed to measure 1–9) |

---

## 8. Key repositories

| Repo | Commit | Licence | Relevance |
|---|---|---|---|
| [ThreeHats/auto-wall](https://github.com/ThreeHats/auto-wall) | `c11b8fa7ad5923d742722a063b3d4385f68527d8` | MIT | The target. Few ideas, many anti-patterns. |
| [DimitroffVodka/foundry-auto-wall](https://github.com/DimitroffVodka/foundry-auto-wall) | `6fe8e5fd4abbad3160c1c7ee34271f74bbbdee19` | MIT | Centreline mode (Zhang-Suen). Tiny AI-assisted repo, so take ideas only. |
| [MrPrimate/auto-grid](https://github.com/MrPrimate/auto-grid) | `a52c174a5dc53b168e70984ec555814455c3fa37` | MIT | Grid detection (template scan, harmonics). |
| [danielgatis/rembg](https://github.com/danielgatis/rembg) | n/a | MIT; per-model weight licences | Optional void prior. |

---

## Confidence assessment

**Certain** (read from code at the pinned SHAs):
- The licences.
- AutoWall has no centreline, door or grid detection.
- AutoWall's contour, merge and snap behaviour, defaults, and the dead `angle_tolerance`.
- enrich-uvtt's exact-equality `_components`, the floor-only weld, the portal input, and the benchmark blind spots.

**Verified by synthetic runs only** (research agents; not on the benchmark art):
- Unjoined L corners become outlines.
- Snap straddle and skew.
- Thin walls vanish under the 7 px close.
- A chevron cap at a door jamb in Floor boundary mode.
- foundry-auto-wall's diagonal-wall loss, and the fix from crossing-number junctions.
- Skeleton gap widening at doors.

**Inference** (untested):
- That extend-to-meet fixes the specific cells in notes #2.
- The causes of the dents (the editor's `joinAtPortals` chord[^56] is a candidate as well as the detector).
- The effects of the black-hat, colour-contrast and user-picked colour ideas on maps 04/05.
- Why 100 px wasn't offered for map 04.
- That background removal is a poor fit for full-bleed maps.

**Not done:**
- AutoWall was never run.
- AutoWall's Discord and website feedback weren't reachable. GitHub has 5 issues, none about detection[^27].
- Some GUI line numbers in AutoWall are within a few lines rather than exact.

**Assumption:** "AutoWall" means ThreeHats/auto-wall, the repo you cloned.

---

[^1]: [LICENSE:1-3](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/LICENSE#L1-L3)
[^2]: [README.md:300-302](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/README.md#L300-L302)
[^3]: [README.md:18](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/README.md#L18) vs [README.md:160](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/README.md#L160)
[^4]: [src/wall_detection/detector.py:5-257](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/detector.py#L5-L257)
[^5]: [src/wall_detection/detector.py:49](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/detector.py#L49)
[^6]: [src/wall_detection/detector.py:59-104](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/detector.py#L59-L104)
[^7]: [src/wall_detection/detector.py:260-296](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/detector.py#L260-L296)
[^8]: [src/wall_detection/detector.py:322-442](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/detector.py#L322-L442)
[^9]: [src/wall_detection/detector.py:461-511](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/detector.py#L461-L511)
[^10]: [src/wall_detection/detector.py:702-782](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/detector.py#L702-L782)
[^11]: [src/core/selection.py:322-385](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/core/selection.py#L322-L385)
[^12]: [src/core/image_processor.py:504-527](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/core/image_processor.py#L504-L527); [src/core/contour_processor.py:12-40](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/core/contour_processor.py#L12-L40)
[^13]: [src/wall_detection/mask_editor.py:223-385](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/mask_editor.py#L223-L385)
[^14]: [src/wall_detection/mask_editor.py:758-806](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/mask_editor.py#L758-L806)
[^15]: [src/wall_detection/mask_editor.py:626-755](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/mask_editor.py#L626-L755)
[^16]: [src/wall_detection/mask_editor.py:909-967](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/mask_editor.py#L909-L967)
[^17]: [src/wall_detection/mask_editor.py:560-623](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/mask_editor.py#L560-L623)
[^18]: [src/wall_detection/mask_editor.py:387-482](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/mask_editor.py#L387-L482) (erosion-based Thin tool; repo-wide grep and `git log -S` for skeleton/centerline/ximgproc found nothing)
[^19]: [src/wall_detection/mask_editor.py:970-1080](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/wall_detection/mask_editor.py#L970-L1080) (`pixels_per_grid` at :1003, empty `portals` at :1066)
[^20]: [src/gui/image_viewer.py:1117-1182](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/gui/image_viewer.py#L1117-L1182)
[^21]: [src/core/background_remover.py:41-70](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/core/background_remover.py#L41-L70)
[^22]: [detection_presets.json:2-52](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/detection_presets.json#L2-L52)
[^23]: [src/gui/app.py:754-769](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/gui/app.py#L754-L769)
[^24]: [src/gui/export_panel.py:88-170](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/gui/export_panel.py#L88-L170)
[^25]: [src/gui/preset_manager.py:26-158](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/gui/preset_manager.py#L26-L158)
[^26]: [tests/test_detector.py](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/tests/test_detector.py) (smoke tests only; `.github/workflows/build.yml` has no test step)
[^27]: [ThreeHats/auto-wall issue #9](https://github.com/ThreeHats/auto-wall/issues/9)
[^28]: ThreeHats/auto-wall commits 83d61d3 (Canny 255/106 retune, 2025-04-03) and b7f1c13 (`RETR_EXTERNAL` → `RETR_CCOMP`, 2025-04-04), from `git log` on the local clone
[^29]: ThreeHats/auto-wall commit 3d1dab3 (hatching removal added, 2025-04-18), from `git log` on the local clone
[^30]: [src/gui/export_panel.py:569-612](https://github.com/ThreeHats/auto-wall/blob/c11b8fa7ad5923d742722a063b3d4385f68527d8/src/gui/export_panel.py#L569-L612)
[^40]: enrich-uvtt `src/enrich_uvtt/wall_cleanup.py:299-315` (`_components`, exact-equality union-find) and `:339-345` (span ≤ 2.0 → outline)
[^41]: enrich-uvtt `src/enrich_uvtt/wall_cleanup.py:106-137` (`_weld_corners`) and `:222` (called only when `blocked is not None`)
[^42]: enrich-uvtt `src/enrich_uvtt/wall_cleanup.py:25-27` (`_snap`), constants `:13-22`
[^43]: enrich-uvtt `src/enrich_uvtt/wall_cleanup.py:140-222` (`merge_collinear`)
[^44]: enrich-uvtt `src/enrich_uvtt/wall_detect.py:148-182` (`paired_edges`)
[^45]: enrich-uvtt `src/enrich_uvtt/wall_detect.py:106-131` (`_floor_mask`; 7 px open/close at :116-120)
[^46]: enrich-uvtt `src/enrich_uvtt/wall_detect.py:40-41` (`INSET`, `_SUBPIXEL`) and `:84-103` (`_floor_walls`)
[^47]: enrich-uvtt `src/enrich_uvtt/wall_detect.py:31-37` (`pick_strategy`)
[^48]: enrich-uvtt `src/enrich_uvtt/portals.py:14-22` (constants), `:56-73` (`_gap_portals`), `:76-95` (`_wood_portals`), `:164-185` (`_snap_and_cut`)
[^49]: enrich-uvtt `src/enrich_uvtt/app.py:113-133` (`detect_wall_layers`; structural-only portal input at :119-123)
[^50]: enrich-uvtt `src/enrich_uvtt/grid.py:6-46` (`detect_grid`)
[^51]: enrich-uvtt `src/enrich_uvtt/benchmark.py:27-29` (tolerances) and `:185-205` (`run_case`: auto strategy at :194; structural + outlines scored together at :201)
[^52]: enrich-uvtt `tests/test_wall_cleanup.py:16-30`
[^53]: enrich-uvtt `docs/adr/0001-python-backend-for-detection.md`; `pyproject.toml:6-13`
[^54]: enrich-uvtt `.scratch/battlemat-to-uvtt/research/detection-approaches.md` (§1 table) and `.scratch/battlemat-to-uvtt/issues/03-detection-approaches.md`
[^56]: enrich-uvtt `src/enrich_uvtt/static/portal_wall.js:269` (`joinAtPortals`)
[^60]: [LICENSE:1-9](https://github.com/DimitroffVodka/foundry-auto-wall/blob/6fe8e5fd4abbad3160c1c7ee34271f74bbbdee19/LICENSE#L1-L9)
[^61]: [scripts/detect-core.js:95-127](https://github.com/DimitroffVodka/foundry-auto-wall/blob/6fe8e5fd4abbad3160c1c7ee34271f74bbbdee19/scripts/detect-core.js#L95-L127) (Zhang-Suen)
[^62]: [scripts/detect-core.js:184-218](https://github.com/DimitroffVodka/foundry-auto-wall/blob/6fe8e5fd4abbad3160c1c7ee34271f74bbbdee19/scripts/detect-core.js#L184-L218) (spur pruning)
[^63]: [scripts/detect-core.js:220-307](https://github.com/DimitroffVodka/foundry-auto-wall/blob/6fe8e5fd4abbad3160c1c7ee34271f74bbbdee19/scripts/detect-core.js#L220-L307) (junction collapse and tracing)
[^64]: [scripts/detect.js:55-100](https://github.com/DimitroffVodka/foundry-auto-wall/blob/6fe8e5fd4abbad3160c1c7ee34271f74bbbdee19/scripts/detect.js#L55-L100)
[^65]: [scripts/wallgen.js:105-155](https://github.com/DimitroffVodka/foundry-auto-wall/blob/6fe8e5fd4abbad3160c1c7ee34271f74bbbdee19/scripts/wallgen.js#L105-L155)
[^66]: [README.md:46](https://github.com/DimitroffVodka/foundry-auto-wall/blob/6fe8e5fd4abbad3160c1c7ee34271f74bbbdee19/README.md#L46)
[^70]: MrPrimate/auto-grid@a52c174 `GridDetector.ts:129-173` (template scan; harmonic comment at :129-132)
[^71]: MrPrimate/auto-grid@a52c174 `GridDetector.ts:204-308` (tile consensus, prior-gated); `LICENSE.md:1-3` (MIT)
[^72]: MrPrimate/auto-grid@a52c174 `SceneGridDetector.ts:261-277` (six candidates incl. ×2/÷2) and `:327-338` (3×3 box hint)
[^80]: [huggingface.co/briaai/RMBG-2.0](https://huggingface.co/briaai/RMBG-2.0) (CC BY-NC 4.0, gated)
[^81]: [ZhengPeng7/BiRefNet LICENSE](https://github.com/ZhengPeng7/BiRefNet/blob/main/LICENSE) (MIT)
[^82]: [xuebinqin/U-2-Net LICENSE](https://github.com/xuebinqin/U-2-Net/blob/master/LICENSE) (Apache-2.0)
[^83]: [danielgatis/rembg LICENSE.txt](https://raw.githubusercontent.com/danielgatis/rembg/main/LICENSE.txt) (MIT)
[^90]: [OpenCV: opening, closing, top-hat, black-hat](https://docs.opencv.org/4.x/d3/dbe/tutorial_opening_closing_hats.html)
[^91]: [OpenCV: clustering (`cv2.kmeans`)](https://docs.opencv.org/4.x/d5/d38/group__core__cluster.html)
[^92]: [OpenCV: inpainting](https://docs.opencv.org/4.x/d7/d8b/group__photo__inpaint.html)
