# Detection approach bake-off

Type: prototype
Status: resolved
Blocked by: 03, 04, 09

## Question

Which detection approach produces the most useful draft on the benchmark set? Compare the shortlist from [Detection approaches for battlemat features](03-detection-approaches.md): classical computer vision for the grid (pixels-per-grid) and walls, and SAM 3 text prompts vs. a vision-LLM for portals and lights. Build rough throwaway detectors, run them on the benchmark set, and judge each draft with the GM. Useful means the GM would rather correct it than draw the features from scratch. Watch for thick walls producing double outlines, and for battlemats with no drawn grid.

For the two Zeitgeist maps, run detectors on the door-stamped `*-doors.webp` image, not the original. Compare walls as segments with a positional tolerance of at least 0.12 grid. See the gaps recorded in [Convert Foundry scenes into benchmark answer keys](09-convert-foundry-answer-keys.md).

## Answer

Use **classical computer vision for everything**: grid, walls, portals, and lights. No ML model and no GPU are needed. The GM judged the classical drafts useful on 5 of 7 benchmark maps (Weeping Crypt, Sixth Facet, Hollow Deeps, Guard Room, Candlelit Undercroft). They were not useful on Lake Tower, where every approach failed, or on Bone Crypt, which had too many artefacts.

- **Grid:** score each square size that tiles the image exactly by the periodicity of its edge projections, then take the smallest near-best size of at least 50 px. It is right on every procedural and pixel-art map, gridded or gridless, but wrong on both painted gridless maps, and its confidence doesn't flag those. The GM therefore always confirms the grid, and the other detectors run on the confirmed grid.
- **Walls:** there are two strategies, picked automatically from the image border.
  - **Floor boundary** (a uniform "void" border): outline the walkable floor. This gives no double outlines.
  - **Paired edges** (any other border): the centreline between two parallel straight edges 0.1–0.5 grid apart, i.e. both faces of a thick wall.
  - Both are followed by a merge of collinear and near-parallel segments and a snap to half-grid. Wall F1 at 0.3 grid tolerance: Weeping Crypt 1.00, Sixth Facet 0.88, Hollow Deeps 0.94, Lake Tower 0.54, Bone Crypt 0.53, Guard Room 0.80, Undercroft 0.66.
  - The auto-pick can be wrong (paired edges is cleaner on Bone Crypt), so the GM can switch strategy and re-detect walls. Furniture edges (rugs, tables, benches) become stray walls on painted maps.
- **Portals:** find brown, door-sized bars whose two ends both touch a wall, plus ~1-cell gaps between collinear walls. This found 22/32 key portals (Weeping Crypt 11/11), against 13/32 for Qwen2.5-VL and 1/32 for SAM 3. It can't tell windows from doors; the GM toggles them in review.
- **Lights:** small bright warm blobs (flames) found 22/30. Misses are unlit torches; extras are yellow decorations. SAM 3 was best (25/30, fewest extras, and it found some unlit torches) but took 7–27 min per map on CPU. The GM chose instant classical detection and will fix lights in review.
- **No escape hatch** for a bad draft: the GM deletes what's wrong during normal review.

The ML arms are not worth carrying: both were weak on portals across art styles, and both cost CPU time far above the minutes-per-map budget. Full numbers and overlays are in the prototype gallery.

## Prototype

The captured source is on the `prototype/detection-bake-off` branch (worktree `../enrich-uvtt.worktrees/prototype/detection-bake-off`). It includes the classical, Qwen2.5-VL (Ollama), and SAM 3 arms, the scoring harness, and `make_gallery.py`. Run `run_bakeoff.py classical` and then `make_gallery.py` for the gallery at `out/index.html`. `out/` is git-ignored because it contains benchmark map art; the ML arms' cached drafts live there too.