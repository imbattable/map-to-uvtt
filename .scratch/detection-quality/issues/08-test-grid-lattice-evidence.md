# 08: Prototype grid-lattice evidence

**What to build:** A reproducible, throwaway experiment that measures whether simple image features along grid-aligned edges distinguish answer-key walls from non-walls on the difficult maps, informing a separate design decision if it passes.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Use the answer-key grid and sample full- and half-grid edge strips about 0.5 grid wide; measure mean darkness, Lab contrast between neighbouring cell interiors, edge energy and local texture variation.
- [x] Mark candidate edges by overlap with answer-key walls, excluding portal gaps.
- [x] Report ROC-AUC per map and per feature, plus parameters and runtime; do not pool maps.
- [x] Pass only if one feature, or one combination fixed before inspecting results, reaches ROC-AUC ≥ 0.80 on both 04 and 05. Map 03 is outside the pass mark and keeps its current contour path.
- [x] Record a failure and stop this approach if it misses the pass mark. A pass leads to a separate design decision and ticket.
- [x] Keep the experiment outside production detection; do not merge it into the product.

## Comments

**2026-12-14 — Pass.** The same fixed combination reached ROC-AUC **0.92709 on 04** and **0.98824 on 05**, above 0.80 on each. Lab contrast and texture also passed individually. This measures how well the scores rank strips, not whether a draft has usable walls: only 200 of 17,313 scored strips on 04 were walls. [Separate design decision](../../grid-lattice/issues/01-decide-wall-strategy.md); no production change. 03 stays on its contour path and did not count toward the decision.

**Method.** The four scores and the sole combination were frozen in `77c5afa81cf20006f99fff0ab6ab6b2416f5f8c4` before running 04 or 05. Based on [structure extraction, E1](../research/structure-extraction.md):

- Use the answer key's map dimensions, not grid detection. Resize the battlemat to 32 px/grid by area averaging. From every half-grid position, take each horizontal and vertical segment of length 0.5 or 1 grid that fits. Centre a 0.5-grid-wide strip on it. Clip samples at the image boundary.
- Rasterise answer-key walls and portal bounds as one-pixel strokes at that resolution. Exclude a strip if any portal stroke touches it. Mark it wall if a wall stroke covers at least half its length in projection (count columns containing a stroke, or rows for vertical strips).
- Score darkness as 255 minus mean grayscale, Lab contrast as the Euclidean distance between mean Lab colours in the two neighbouring interiors (same span, 0.25–0.75 grid away on each side; zero if one side is missing), edge energy as mean 3×3 Sobel gradient magnitude, and texture as grayscale standard deviation.
- Higher means more wall-like for every score. The combination averages the four ranks with equal weight within each map, before portal exclusions. Compute ROC-AUC by rank sum on the remaining strips of each map, with average ranks for ties. No pooling across maps.

| Battlemat | Input px/grid | Wall | Non-wall | Excluded | Darkness | Lab | Sobel | Texture | Mean rank | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 Weeping Crypt | 70 | 1,249 | 17,913 | 176 | 0.38852 | 0.98119 | 0.96153 | 0.94564 | 0.99807 | 0.680 |
| 02 Sixth Facet | 150 | 358 | 4,414 | 96 | 0.41954 | 0.77428 | 0.95428 | 0.92558 | 0.91479 | 0.295 |
| 03 Hollow Deeps | 70 | 814 | 18,524 | 0 | 0.43773 | 0.99669 | 0.98855 | 0.92327 | 0.99847 | 0.746 |
| 04 Lake Tower | 100 | 200 | 17,113 | 97 | 0.85093 | 0.82050 | 0.75892 | 0.88897 | 0.92709 | 1.029 |
| 05 Bone Crypt | 70 | 652 | 7,758 | 0 | 0.41481 | 0.86653 | 0.92814 | 0.90438 | 0.98824 | 0.902 |
| Extra: Guard Room | 70 | 374 | 4,478 | 16 | 0.35721 | 0.89246 | 0.90477 | 0.88177 | 0.97244 | 0.535 |
| Generator: Candlelit Undercroft | 70 | 1,171 | 18,023 | 144 | 0.96582 | 0.81347 | 0.96073 | 0.99205 | 0.99151 | 2.162 |

**Reproduce.** The script lives only on local branch `prototype/grid-lattice`. From a clean worktree, run the frozen commit against the main checkout's benchmark folder. Timings include file reads through scoring (6.349 s total, excluding interpreter startup and imports): Windows, Python 3.14.7, OpenCV 5.1.0 with one thread, NumPy 2.5.5.

```powershell
git switch --detach 77c5afa81cf20006f99fff0ab6ab6b2416f5f8c4
uv run --locked python scripts\prototype_grid_lattice.py --benchmark 'C:\Repos\Personal\enrich-uvtt\benchmark'
git switch -
```

**2026-12-14:** Findings recorded in `79913f7`. The experiment remains only on `prototype/grid-lattice` at `77c5afa`; the [design decision](../../grid-lattice/issues/01-decide-wall-strategy.md) is separate.
