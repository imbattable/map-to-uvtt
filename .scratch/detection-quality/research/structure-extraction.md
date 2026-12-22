# Simplified-structure extraction for battlemaps: edge/structure algorithms and where they plug into enrich-uvtt

Citations are numbered `[n]` and listed at the end. Anything tagged **(inference)** is my reasoning, not a sourced fact. Any "(not verified)" means I did not reach a primary source. I could not read PDFs with the fetch tool, so paper details come from arXiv abstract pages, project pages, READMEs and source files.

## 1. Executive summary

**Yes, there are usable approaches, but a general-purpose edge detector is not the best "structure".** The best structure for this domain is a **grid-lattice graph**. The detected grid already gives the vertices (grid corners) and the candidate edges (full and half grid segments) of a planar graph. What the image-processing methods supply is evidence per edge, not the structure itself. This is the same formulation HEAT uses (corner candidates plus edge classification between them, producing a planar graph) [27], except that the candidates are known for free **(inference)**.

**Ranking** by expected gain on the known problems (thick walls with two faces, texture false pairs, slim portals, corner dents) divided by cost:

| # | Approach | Why it ranks here | Cost |
|---|---|---|---|
| 1 | **Grid-lattice edge classification** (own code, core OpenCV + numpy). Per lattice edge, sample a strip of evidence (ridge/darkness vs both neighbour cells, contrast, edge energy, texture). Decode with a 1-D DP along each line plus vertex-degree/closure pruning. | Directly addresses the double faces and false pairs. Output is already snapped, connected, and has no half-thickness gaps at corners. An "opening" label gives portals as gaps between wall evidence. | Medium-low. No deps, no licence issues. |
| 2 | **Polarity and band-contrast filter on the existing LSD pairing.** OpenCV's LSD already returns oriented segments (strictly oriented by gradient) and a width per segment [2]. Pair only antiparallel pairs with the correct polarity and a uniform band colour. | Cheap fix for the "no polarity check" problem: planks and rugs are alternating-polarity or uniform-fill bands. Reuses the current code. | Low. |
| 3 | **Texture suppression before LSD / floor mask.** Contrib `rollingGuidanceFilter` / `l0Smooth` / `bilateralTextureFilter`, or core `bilateralFilter` / `pyrMeanShiftFiltering` / `medianBlur`. | Helps painted texture, but the scale ambiguity is real: plank joints are about the same size as thin walls, so a scale-based filter cannot separate them **(inference)**. | Low in code. Needs contrib (about +11 MB wheel) for RGF and L0 [7]. |
| 4 | **Colour-class region step: Lab k-means or `grabCut`, then a wall band, then skeleton and a crossing-number junction graph.** | Gives polarity and band colour for free and handles pixel-art and flat-colour maps. | Medium. `ximgproc.thinning` is contrib, or write a numpy thinning. |
| 5 | **Optional learned edges (DexiNed ONNX via `cv2.dnn`) as a feature channel in #1, not as primitives.** | The sample is shipped in OpenCV 5 and the code is MIT [13][15]. The weights were trained on BIPED photos; their provenance and licence are not verified, and the domain gap is large. | Medium. Needs a model download, and a clear decision on weight provenance. |

**Not recommended:**
- Wireframe parsers (L-CNN, HAWP, DeepLSD, SOLD2) are PyTorch models trained on photos [20]–[24], and the lattice already gives the junction structure.
- Floor-plan deep nets are non-commercial or GPL: CubiCasa5K data is CC BY-NC 4.0 [27], HEAT weights are non-commercial [27], and DeepFloorplan is GPL-3.0 [27].
- GPL/AGPL code: potrace [30], PyMaxflow [35], ELSDc [25], and original LSD code [5] (OpenCV's reimplementation is fine, see §2).
- Structured Edge forests and RCF carry non-commercial terms [18][19].

I do not know whether enrich-uvtt will be distributed commercially. The licence flags above matter only if it will.

## 2. Context and an OpenCV 5.x availability map (verified)

- **Working resolution.** The pipeline already works at 24 px/grid (floor mask) and 40 px/grid (LSD) [37]. Heavy filters can run at that scale rather than on a ~4000×3000 image (4000×3000 at 70 px/grid is about 57×43 grid cells, so about 2300×1700 px at 40 px/grid) **(inference)**.
- **OpenCV 5.x main modules** are calib, core, dnn, features, flann, geometry, highgui, imgcodecs, imgproc, objdetect, photo, ptcloud, stereo, stitching, video and videoio [1]. `ximgproc` is **not** in that list, so it is contrib-only.
- **`opencv-python-headless` 5.1.0.95** is about 45.6 MB (win wheel). `opencv-contrib-python-headless` 5.1.0.95 is about 56.3 MB [7]. They are mutually exclusive, so swapping adds about 11 MB.
- **In 5.x `geometry` (core):** `approxPolyDP`, `approxPolyN` (approximate to N vertices), `Subdiv2D`, `minAreaRect`, `fitLine`, `convexHull`, `contourArea` [6]. `cv::buildMST` is also in `geometry` [6].
- **In 5.x `imgproc` (core):** `createLineSegmentDetector`, `HoughLinesP`, `HoughLinesPointSet`, `pyrMeanShiftFiltering`, `bilateralFilter`, `watershed`, `grabCut`, `distanceTransform`, `connectedComponentsWithStats`, `medianBlur`, `findContours` [2].
- **In core `photo`:** `edgePreservingFilter` and `fastNlMeansDenoisingColored` [photo.hpp, 2]. `kmeans` is in core.
- **5.1 additions:** the new DNN engine loads ONNX and TFLite, `cv::linearAssignment`, and the Oklab colour space [1].
- **LSD licence history** (verified in source):
  - The header note says LSD was removed from 3.4.6–3.4.15 and 4.1.0–4.5.3 "due original code license conflict" and restored after the NFA code was published under MIT [2][3][4].
  - The original LSD (IPOL) is AGPL-3.0-or-later [5]. OpenCV's restored implementation is the BSD-style one, so using `cv2.createLineSegmentDetector` carries no AGPL obligation **(inference from the header note; I did not audit lsd.cpp for residual AGPL code)**.

## 3. Family 1 — Structure–texture separation / edge-preserving smoothing

| Method | In headless core? | Notes |
|---|---|---|
| **Relative Total Variation** (Xu, Yan, Xia, Jia, SIGGRAPH Asia 2012) | **No** | Project page offers Matlab code only [9]. A pure-Python port exists but uses `scipy.sparse` [12]. I found no RTV in the ximgproc headers I inspected [8] (not a full-repo search). |
| **L0 gradient minimization** (Xu, Lu, Xu, Jia, 2011) | No, contrib `ximgproc.l0Smooth(src, dst, lambda=0.02, kappa=2.0)` [8] | The project page says it helps edge extraction [10]. |
| **Rolling Guidance Filter** (Zhang, Shen, Xu, Jia, ECCV 2014) | No, contrib `ximgproc.rollingGuidanceFilter(d=-1, sigmaColor=25, sigmaSpace=3, numOfIter=4)` [8] | Page lists texture-separation and edge-detection examples [11]. |
| Guided filter, domain transform, adaptive manifold, fast global smoother | No, contrib [8] | |
| `bilateralTextureFilter` (Cho et al. 2014, structure-preserving texture filtering) | No, contrib [8] | |
| Anisotropic diffusion (Perona–Malik) | No, contrib `ximgproc.anisotropicDiffusion` [8] | |
| `bilateralFilter`, `pyrMeanShiftFiltering`, `medianBlur` | **Yes** [2] | |
| `photo.edgePreservingFilter`, `fastNlMeansDenoisingColored` | **Yes** (photo) [2] | |
| Kuwahara | Not found in the OpenCV lists I checked | Not verified either way. |

**Core idea (own words).**
- **RTV:** it measures how much a window's gradients cancel (inherent variation) against the windowed total variation. Texture has high total variation but low net directional change; structure has both. The paper's abstract states the measures and an "efficient optimization system" [9].
- **RGF:** a Gaussian blur removes everything smaller than a chosen scale. Then a joint filter is iterated using the previous output as guide, so large edges re-sharpen while small structure stays gone [11]. It is scale-aware, which is its main selling point.
- **L0:** it minimises the number of non-zero gradients, producing a piecewise-constant image [10].

**Key parameters.**
- RTV: λ, σ (window), sharpness, iterations. The port's defaults are λ=0.01, σ=3, sharpness 0.02, maxIter=4 [12].
- RGF: `sigmaSpace` sets the smallest structure kept.
- L0: `lambda`.

Express scales in grid units so they stay valid across maps, for example σ ≈ 0.05–0.1 grid, which is 2–4 px at 40 px/grid **(inference)**.

**Pure-numpy possibilities (inference).**
- RTV's sparse linear solve would need scipy, or hand-rolled iterative solvers.
- An RGF-style loop can be built from `cv2.boxFilter` using a guided-filter backend; the RGF page lists the guided filter as a valid joint filter [11]. This is cheap and core-only.

**Runtime (inference).** At 40 px/grid, `bilateralFilter`, `medianBlur` and `pyrMeanShiftFiltering` should be sub-second to a few seconds. RGF with a guided backend should be about 1 s. A Python RTV with scipy is probably tens of seconds. None of this is measured.

**Texture robustness and battlemap fit (inference).** These are strong at removing fine paint noise and gradients. They are weak when the texture's scale matches the thin walls' scale (plank joints, stone courses, tile joints at 0.1–0.5 grid). That is exactly where the false paired edges come from.

**Insertion.** Apply to the working-resolution image before `paired_edges` (LSD) and before `_floor_mask` [37]. Evaluate per-map, since L0 will stair-step the painted gradients.

## 4. Family 2 — Line/curve segment detectors

**LSD (core).**
- Output: `lines` as (x1,y1,x2,y2), "strictly oriented depending on the gradient", plus `width` and `prec` vectors; `nfa` only with `LSD_REFINE_ADV` [2].
- Defaults: `refine=LSD_REFINE_STD, scale=0.8, sigma_scale=0.6, quant=2.0, ang_th=22.5, log_eps=0, density_th=0.7, n_bins=1024` [2].
- The current code calls it with defaults [37], so it runs at 0.8× internal scale **(inference from the defaults; the call is `createLineSegmentDetector().detect`)**.
- **Free polarity (inference):**
  - The oriented endpoints encode the gradient direction, so each segment's polarity (which side is darker) is known.
  - A wall band between two lighter floors yields two faces whose orientations are opposite in a fixed sense. Planks and rugs yield other combinations.
  - The sign convention is not documented in what I read. Calibrate it empirically on benchmark map 01.
- `width` gives a second sanity check on face thickness (inference).

**EDLines / Edge Drawing (contrib).**
- Class `cv::ximgproc::EdgeDrawing` (Python `cv.ximgproc.createEdgeDrawing()`) implements ED, EDLines, EDPF, EDCircles and ColorED [8].
- Methods: `detectEdges`, `detectLines`, `detectEllipses`, `getSegments`, `getEdgeImage`, `getGradientImage`, `setParams`.
- Parameters: EdgeDetectionOperator (PREWITT/SOBEL/SCHARR/LSD), GradientThresholdValue, AnchorThresholdValue, ScanInterval, MinPathLength, Sigma, NFAValidation, MinLineLength, LineFitErrorThreshold, and others [8].
- `getSegments` exposes pixel edge chains. These could be fed to `approxPolyDP` for the curved cave walls **(inference)**.
- In imgproc 5.x it is not core [2][8].

**FastLineDetector (contrib).**
- `createFastLineDetector(length_threshold=10, distance_threshold=1.414, canny_th1=50, canny_th2=50, canny_aperture_size=3, do_merge=False)` [8].
- It has a built-in merge option but no NFA validation **(inference; the documented signature has none)**.

**ELSD/ELSDc (ellipse and arc detection).** `viorik/ELSDc` is AGPL-3.0 [25]. Avoid unless the project can take AGPL.

**Hough (core).** `HoughLinesP`, `HoughLinesPointSet` [2]. These are sensitive to texture. They are only useful for a global orientation histogram **(inference)**.

**Newer:** "Level-line Guided Edge Drawing for Robust Line Segment Detection" (arXiv 2305.05883) exists [36]. I read only the title.

**Segment merging and regularisation.** Nothing in OpenCV core does it, other than FLD's merge flag [8]. Keep `merge_collinear` in wall_cleanup [37].

**Fit.** LSD is already doing the job; the gap is validation (polarity, band colour, periodicity), not detection.

## 5. Family 3 — Learned edge/boundary detectors

| Model | Code licence | Weights | Notes |
|---|---|---|---|
| **DexiNed** (Soria et al.; arXiv 2112.02250) | MIT [15] | ONNX in OpenCV zoo / sample [13][14]; trained on BIPED (photos) [15]. BIPED licence not verified. | Paper abstract says it can be trained from scratch and generalises to other datasets [15]. |
| **TEED** (Soria et al., ICCV 2023, arXiv 2308.06468) | MIT [16] | PyTorch weights in repo [16] | 58K parameters, trains in <30 min on BIPED, crisp edges [16]. ONNX export needs a one-time torch step. |
| **PiDiNet** | MIT text + "research purpose only, commercial use should be contacted with authors first" [17] | not checked | |
| **HED** | Caffe BSD-2 style [18] | not verified | |
| **RCF** | CC BY-NC-SA 4.0 [18] | | Non-commercial only. |
| **Structured Edge forests** (Dollár & Zitnick) | Microsoft Research License: non-commercial [19] | OpenCV needs a `model.yml.gz` [8] | `ximgproc.createStructuredEdgeDetection(model)` [8]. |

**DexiNed in OpenCV 5 (verified):**
- `samples/dnn/edge_detection.py` runs it through `cv.dnn.readNetFromONNX` [13].
- `models.yml` entry: `edge_detection_dexined_2024sep.onnx`, mean [103.5, 116.2, 123.6], 512×512, rgb false [13].
- The zoo README says the ONNX file has a fixed input shape but OpenCV DNN infers on the exact image shape; it requires OpenCV ≥ 5.0.0 [14].
- Post-processing is sigmoid plus min-max, taking the last (fuse) output [13].
- Input must be a multiple of 16 (DexiNed downsamples 16×) **(inference)**.

**ONNX runtime feasibility.** The DNN module in 5.x is sufficient, so no onnxruntime is needed for DexiNed. For TEED you would export once with torch and ship the ONNX file **(inference)**.

**Runtime (inference).** DexiNed on CPU at 2400×1800 is likely seconds to tens of seconds; tile if needed. Not measured.

**Texture robustness and battlemap fit (inference).** Learned edges trained on photos favour object contours and may suppress fine texture better than gradients. They will still fire on furniture, rugs and shadows, and the domain gap to painted top-down maps is untested. Use them as an *evidence channel* for the lattice edge classifier, not as the structure.

**Line-art / anime sketch extractors:** not researched (gap).

## 6. Family 4 — Wireframe / junction-line parsers

| Model | Output | Licence (code) | Weights/notes | Source |
|---|---|---|---|---|
| **L-CNN** (ICCV 2019, arXiv 1905.03246) | junctions + vectorised lines, end-to-end | MIT | HuggingFace weights; README: `-d ""` forces CPU | [20] |
| **HAWP** (CVPR 2020, arXiv 2003.01663; v3 arXiv 2210.12971) | line segments via a 4-D attraction-field map | MIT | v3 checkpoint in predict command; 29.5 FPS on a GPU per abstract | [21] |
| **LETR** (CVPR 2021, arXiv 2101.01909) | transformer line segments, no edge/junction stage | Apache-2.0 | checkpoints on vcl.ucsd.edu | [22] |
| **DeepLSD** (CVPR 2023, arXiv 2212.07766) | network predicts a line attraction field, converted to a surrogate gradient for a handcrafted LSD-style detector | MIT, and the README states "both models are released under an MIT license" | `deeplsd_wireframe.tar`, `deeplsd_md.tar` | [23] |
| **SOLD2** (CVPR 2021, arXiv 2104.03362) | self-supervised line detection and description | MIT | `sold2_synthetic.tar`, `sold2_wireframe.tar` | [24] |

- **Domain gap:** all are PyTorch models trained on the Wireframe dataset (photos of man-made scenes) or MegaDepth, so there is a large gap to painted top-down maps **(inference)**.
- **CPU feasibility:** unverified at 4000×3000; you would need tiling.
- **Dependencies:** DeepLSD's refinement needs Ceres/GFlags/GLog [23]. PyTorch is an expensive dependency for this project.
- **Conclusion:** poor fit. The lattice already supplies junctions, and these models target photo geometry, not painted walls.

## 7. Family 5 — Region segmentation → boundaries as structure

**Core (headless):**
- `watershed`, `grabCut`, `kmeans`, `pyrMeanShiftFiltering`, `connectedComponentsWithStats`, `distanceTransform` [2].

**Contrib:**
- `ximgproc.segmentation.GraphSegmentation` (Felzenszwalb) and `SelectiveSearchSegmentation` [8].
- SLIC / SEEDS / LSC superpixels [8].
- `ximgproc.thinning` (Zhang-Suen / Guo-Hall) [8].

**scikit-image (not currently a dependency):**
- `skimage.graph` has `rag_mean_color`, `rag_boundary`, `cut_threshold`, `merge_hierarchical`, `cut_normalized`. `RAG` subclasses networkx.Graph [33].
- Dependency cost: scikit-image wheel about 11.3 MB plus scipy about 35 MB (the scipy requirement is from my knowledge, not checked) [32].

**SAM-style "everything" masks:** prior bake-off in the repo found SAM3 poor at 1/32 portals [38]. I did not re-verify.

**How it fits the user's problems (inference).**
- A wall is a thin region of a distinct colour class between two floor regions. If k-means in Lab (k≈3–5) isolates a "wall band" class, that class gives polarity and band colour for free, and the false-pair problem disappears for maps where wall colour is distinct.
- Pipeline: wall-band mask, then skeleton (`ximgproc.thinning`, or an own numpy Zhang-Suen), then a crossing-number junction graph. This matches the AutoWall-review ideas in the repo [38].
- `grabCut` (core) is a GMM + min-cut with a pixel-lattice smoothness term, so it could replace or validate the floor/void thresholding with an MRF **(inference; never tested here)**.
- `cv::buildMST` and `Subdiv2D` [6] can support adjacency and planar-subdivision work without new deps.

**Weakness (inference).** On hand-painted maps with shadows and furniture (04, 05), colour classes smear. Region methods give blobs, not thin structure, unless post-processed.

**Insertion.** `_floor_mask` (replace/validate) and a new wall-band branch alongside `paired_edges` [37].

## 8. Family 6 — Floor-plan raster-to-vector literature

**Deep methods (all trained on floor plans or 3D scans, not paintings):**

| Work | Idea (from abstract) | Code / data licence |
|---|---|---|
| **Liu et al., ICCV 2017 "Raster-to-Vector"** | CNN predicts junctions; integer programming aggregates junctions into primitives (wall lines, door lines, icon boxes) "while ensuring a topologically and geometrically consistent result"; ~90% precision/recall [26] | `art-programmer/FloorplanTransformation`, MIT [26] |
| **Zeng et al. 2019, Deep Floor Plan Recognition (arXiv 1908.11025)** | multi-task net with room-boundary-guided attention [27] | `zlzeng/DeepFloorplan`, GPL-3.0 [27] |
| **CubiCasa5K (arXiv 1904.01920)** | dataset + improved multi-task CNN [27] | CC BY-NC 4.0 [27] |
| **Floor-SP (arXiv 1908.06702)** | room-wise coordinate descent solving dynamic programming; data terms from DNNs, consistency terms (adjacent rooms share corners and walls), model-complexity term [27] | not checked |
| **MonteFloor (arXiv 2103.11161)** | Monte Carlo Tree Search to select room proposals [27] | not checked |
| **HEAT (arXiv 2111.15143)** | detects corners and classifies edge candidates between corners; outputs a planar graph [27] | code, data and weights not for commercial use; otherwise GPL-3.0 terms [27] |
| **RoomFormer (arXiv 2211.15658)** | transformer with two-level queries for polygons and corners [27] | MIT [27] |

**Liu 2017 source facts (verified in the PyTorch port):**
- `pytorch/utils.py` defines `NUM_WALL_CORNERS = 13` junction channels and `isManhattan(line, gap=3)`.
- `pytorch/IP.py` (~1900 lines) uses `from pulp import *`, builds `LpProblem("JunctionFilter", LpMinimize)` and calls `model.solve()`. The Gurobi import is commented out [26].
- Constants include junctionWeight 100, augmentedJunctionWeight 50, wallLineWidth 3, doorLineWidth 2 [26]. The training data (LIFULL) is not shareable.
- PuLP 4.3.1 is MIT, `requires_python >= 3.12` [32]. Whether PuLP bundles a CBC solver binary is not verified.
- The 13-channel breakdown is not verified.

**Classical methods:**
- **Ahmed et al. 2011.** Separate thick, medium and thin lines with successive erosions then dilations. Three iterations leave only the thick walls; one more yields medium walls. Detection rate 89% vs 85% for the reference [28].
- **de las Heras et al. 2014.** Statistical patch-based segmentation finds walls, doors and windows, then a graph is built and structural pattern recognition locates rooms; about 95% accuracy [28].
- **Macé et al. 2010 (Hough / vectorisation):** not fetched.

**Ideas that transfer without deep learning (inference):**
1. **Lattice junction states.** With axis-aligned walls, each lattice vertex has 4 incident edges, so there are 2⁴ = 16 configurations: end/dangle, I, L, T, X, none. Liu's 13 wall-junction channels are not derived here. Penalise dangling vertices except at portals. Run leaf-pruning or local search; a full IP solver is not needed on a lattice this small.
2. **Floor-SP-style DP/shortest path** to trace closed room boundaries on the lattice with edge-evidence costs and a per-corner complexity penalty [27].
3. **HEAT-style formulation:** classify edges between known corner candidates [27].
4. **Thickness separation** (Ahmed) helps only for ink-wall maps (01, 03). On painted maps, plank joints are the same thickness as thin walls, so it does not separate them **(inference)**.
5. **Patch-based wall classifier** (de las Heras). A small classifier on strip features is possible but needs labelled data; the benchmark is only 5 maps.

## 9. Family 7 — Polygon simplification / regularisation

**Classical parts:**
- **Douglas–Peucker (DP):** core `cv2.approxPolyDP` and `approxPolyN` (N-vertex target) [6]. Shapely's `.simplify` also uses DP and has a topology-preserving mode [31] (secondary source). Shapely 2.2.0 is BSD-3 [32].
- **Visvalingam–Whyatt (VW):** removes the vertex with the smallest triangle area. Smoother for organic shapes, needing a different tolerance unit [31] (secondary source). Python options: `simplification` (BlueOak-1.0.0 [32]) or about 30 lines of own code. Fit: caves.
- **potrace** is GPL; a non-GPL "Potrace Professional" must be licensed separately [30]. Its output is Béziers, not polylines. Avoid.

**Building-footprint regularisation (learned, with only the ideas transferable):**
- **PolyWorld** (arXiv 2111.15491): predicts vertices and connects them with a GNN and optimal transport [29]. Weights are under a BlackShark.ai software licence [29].
- **Frame Field Learning** (arXiv 2004.14875, BSD-3 [29]): frame-field-guided polygonisation [29]. For Manhattan maps the frame field is just the grid axes, so axis snapping is the degenerate case **(inference)**.
- **HiSup** (arXiv 2208.00609): hierarchical supervision of vertices, line-segment attraction fields and masks [29]. MIT code (via the GitHub API); its weights licence was not checked.
- **Orthogonalisation / MDL** (Weidner 1996, Zhou & Neumann): no primary source was fetched.

**Insertion.** The `_simplify_off_floor` DP step and `clean_walls`' half-grid snap already exist [37]. A VW option for cave contours and an axis-snap pass for Manhattan maps are the only new things needed.

## 10. Family 8 — Grid-aware structure (highest value)

**Prior art found (limited):**
- **slabforge** (battlemap to TaleSpire slabs): "Read map now" classifies each grid cell from colour and shape in a fraction of a second. Its README states that "a wall is not a colour, it is a boundary: rooms are drawn as lit floor on a dark backdrop, so the wall is wherever the floor stops". It also detects maps that draw walls as their own mid-grey band. It scored 316/320 cells (99%) on a synthetic map [34]. That figure is self-reported and not independently verified. Its stated limits match enrich-uvtt's 0/6 portals on map 02: "a door looks like a floorboard, a rug like a pool" [34].
- **ThreeHats/auto-wall** uses Canny and colour detection [34]. **DimitroffVodka/foundry-auto-wall** uses a centreline mode with presets [34]. Both are already summarised in the repo's prior research [38].
- I found no published paper on dungeon-map digitisation.

**Proposed two-level scheme (inference):**
1. **Cell level:** classify each cell as floor / void / solid using the median Lab colour, dispersion and dark fraction of the inner cell area, with the border-median void colour as reference. Wall segments between floor and non-floor cells fall on the lattice automatically and are naturally closed.
2. **Strip level (for walls thinner than a cell):** a wall thinner than a cell lies *on* the lattice line with floor on both sides, so cell classification cannot see it. Sample a strip about 0.5 grid wide centred on every full and half-grid lattice edge. Compute a polarity-aware ridge score (strip darkness or contrast against both adjacent cell interiors), edge energy, texture variance and a periodicity/repetition measure.
3. **Decode:**
   - **1-D DP/Viterbi** along each lattice line with states {wall, opening, none}, unary costs from the strip features, and a switch penalty (a chain MRF, exactly solvable).
   - **Vertex-degree pruning:** drop dangling walls unless at a portal.
   - **Portals** become gaps of 0.6–1.6 grid between wall evidence that continues on both sides, plus the existing wood-bar detector.
4. **Offsets and fallback:** hand-painted maps may sit off the lattice by a fraction of a grid. Estimate the grid phase before sampling (I did not check whether `grid.py` returns phase; only `(ppg, runners-up)` was seen [37]). For curved cave walls, keep the floor-boundary contour path (map 03 already F1 0.94).

**MRF/graph-cut options and licences:**
- **PyMaxflow** is GPL and requires citing Boykov–Kolmogorov in research publications [35]. Avoid.
- `scipy.sparse.csgraph.maximum_flow`: BSD, scipy dependency (from my knowledge, not verified).
- `skimage.graph.MCP` min-cost paths [33].
- `cv2.grabCut` is in core [2] and is a built-in GMM + graph-cut.
- **DP/Viterbi along a lattice line** needs no dependency.
- OpenCV 5.1's `cv::linearAssignment` [1] is a possible helper for matching.

## 11. Comparison table

| Method | Output primitive | Headless core? | Extra dep | Licence (code / weights) | CPU runtime* | Texture robustness* | Battlemap fit* | Insertion point |
|---|---|---|---|---|---|---|---|---|
| **Lattice edge-strip classifier + DP** (own) | grid edges (wall/opening/none) | Yes | none | n/a | fast | high | high (Manhattan) | after `detect_grid`; replaces/validates `paired_edges` |
| **Cell classifier floor/wall/void** (own) | cell labels | Yes | none | n/a | fast | high | high (thick walls, floor/void) | before `clean_walls` |
| **LSD + polarity/width filter** | oriented segments | Yes [2] | none | BSD-style / n/a [2] | ~1 s | medium | medium-high | `paired_edges` |
| EDLines / ED / EDPF / ColorED | segments + edge chains | No (contrib) [8] | contrib | BSD-style (OpenCV) / n/a | ~1 s | medium | medium (curves via chains) | alt. to `paired_edges` |
| FastLineDetector | segments | No (contrib) [8] | contrib | same | fast | low-medium | low | alt. |
| ELSDc | lines + ellipses | No | standalone | AGPL-3.0 [25] / n/a | n/a | n/a | n/a | avoid |
| Hough P | segments | Yes [2] | none | BSD-style | fast | low | low | orientation histogram only |
| RGF / L0 / bilateralTexture | smoothed image | No (contrib) [8] | contrib (+~11 MB) [7] | Apache-2.0 (contrib) / n/a | 0.5–5 s | medium | medium | before LSD / floor mask |
| bilateral / meanshift / median / photo.edgePreserving | smoothed image | Yes [2] | none | BSD-style / n/a | <1–5 s | low-medium | medium | same |
| RTV | smoothed image | No | scipy (port [12]) | Matlab code [9]; port licence not verified | tens of s | high | medium | before LSD (experiment) |
| Lab k-means / `grabCut` / watershed | regions | Yes [2] | none | n/a | 1–10 s | medium | medium (flat colour) | `_floor_mask`, wall-band branch |
| Felzenszwalb / SLIC / SEEDS | regions/superpixels | No (contrib) [8] or skimage [33] | contrib or skimage | BSD-style / n/a | 1–5 s | medium | low-medium | alt. |
| RAG merge | region graph | No | skimage + scipy [33][32] | n/a | seconds | n/a | low | alt. |
| DexiNed ONNX | edge probability map | Yes (`dnn`) [13] | model file | MIT / BIPED-trained, licence unverified [14][15] | seconds-tens of s | medium-high | unknown | feature channel to lattice classifier |
| TEED | edge map | via ONNX export | torch once | MIT [16] | fast | unknown | unknown | same |
| PiDiNet / RCF / HED / SE forests | edge map | partial | model / Caffe / torch | non-commercial or unclear [17][18][19] | n/a | n/a | n/a | avoid |
| L-CNN / HAWP / LETR / DeepLSD / SOLD2 | wireframe | No | PyTorch | MIT/Apache [20]–[24] / photo-trained | seconds+ | low (photo-trained) | low | not recommended |
| Floor-plan nets (R2V, DFP, CubiCasa, HEAT, RoomFormer) | planar graph | No | PyTorch | MIT / GPL / CC BY-NC / non-commercial [26][27] | n/a | n/a | low | ideas only |
| `approxPolyDP` / `approxPolyN` | simplified polyline | Yes (geometry) [6] | none | BSD-style | fast | n/a | high | `_simplify_off_floor` |
| VW simplification | simplified polyline | no | none (own) | n/a | fast | n/a | medium (caves) | cave contours |
| potrace | Bézier paths | No | external | GPL [30] | n/a | n/a | low | avoid |
| PuLP IP (Liu-style) | consistent graph | No | pulp | MIT [32] | n/a | n/a | optional | optional |
| PyMaxflow | graph cut | No | pymaxflow | GPL [35] | n/a | n/a | n/a | avoid |

\*Runtime, texture robustness and battlemap fit are my estimates **(inference)**. None was measured.

## 12. Proposed "simplified structure" pipeline

```mermaid
flowchart TD
    A[Battlemap image] --> B[detect_grid: ppg and phase]
    B --> C[Resize to working res: 24/40 px per grid]
    C --> D{Texture suppression, optional<br/>RGF / L0 / bilateral / median<br/>sigma in grid units}
    D --> E1[Floor mask + cell classes<br/>floor / void / solid]
    D --> E2[Edge evidence: oriented LSD segments<br/>polarity, width, optional DexiNed channel]
    E1 --> F[Lattice graph<br/>vertices = grid corners<br/>edges = full and half-grid segments]
    E2 --> F
    F --> G[Per-edge strip features<br/>ridge score, contrast to both cells,<br/>texture, periodicity]
    G --> H[Decode: 1-D DP per lattice line<br/>states wall / opening / none]
    H --> I[Vertex-degree pruning and closure<br/>drop dangling edges except at portals]
    I --> J[Walls = chains of lattice edges<br/>snapped, connected, no corner gaps]
    I --> K[Portals = gaps 0.6-1.6 grid between<br/>collinear wall runs + wood bars]
    E1 --> L[Curved-wall fallback:<br/>floor-boundary contour, approxPolyDP / VW]
    L --> J
    J --> M[clean_walls and UVTT export]
    K --> M
```

## 13. Cheap experiments (not run)

Metrics for every experiment: **wall F1 at 0.3 grid tolerance**, **outline-misclassification count** (components ≤2 grid misclassified as walls or vice versa), **portal recall**, and runtime. Report per map (01–05) against the baselines (F1 1.00 / ~0.88–0.90 / 0.94 / ~0.54 / ~0.53) [37].

1. **E1: Edge separability (no pipeline change).** For each lattice edge (full and half grid) on the 5 maps, compute simple strip features (mean darkness, Lab contrast between the two adjacent cells, Sobel energy, texture std). Measure ROC-AUC against ground-truth wall presence. If AUC is high, the lattice approach will work; if not, stop.
2. **E2: Polarity filter on LSD pairing.** Use LSD orientation to require antiparallel, correct-polarity pairs and uniform band colour. Count false pairs from planks and rugs on maps 02, 04, 05, and F1.
3. **E3: Texture suppression ablation.** RGF vs bilateral vs `pyrMeanShiftFiltering` vs median at σ ∈ {0.03, 0.06, 0.1} grid, before LSD. Track the segment count, wall recall and false-pair count.
4. **E4: Colour-class wall band.** k-means in Lab at 24 px/grid, k=3..5. Check whether GT wall pixels form a distinct cluster per map; then try skeleton + junction graph on 01 and 05 (pixel-art).
5. **E5: `grabCut` vs current floor mask.** Measure outline misclassification and F1 where the floor-boundary strategy is used.
6. **E6: Lattice decode.** Build the DP/degree-pruning decoder on E1's features. Compare F1, closed-room rate, corner-gap length, and the dent count near portals.
7. **E7: Portal recall.** Gap detection by evidence continuity (wall evidence on both sides, none across the gap). Score recall on map 02's 6 portals plus the other maps.
8. **E8: DexiNed channel.** Compare its AUC against Sobel on the E1 set; measure runtime at 2400×1800 (multiple of 16) and tiled.
9. **E9: Extend-to-meet / corner gap.** Measure mean endpoint-to-corner gap before and after extend-to-meet and node snapping.

## 14. Confidence

**Verified (from sources):**
- OpenCV 5.x core vs contrib placement for the functions listed [1][2][6][8].
- LSD licence history, oriented segments, `width`, and default parameters [2][3][4]. Original LSD is AGPL [5].
- DexiNed in the OpenCV 5 sample and zoo, and the MIT code licences [13][14][15].
- Repo licences for PiDiNet, RCF, HEAT, CubiCasa, PolyWorld, HAWP, LETR and SE forests [17][18][19][21][22][27][29].
- Liu 2017 abstract and the PuLP-based IP source in the PyTorch port [26].
- Abstracts for Floor-SP, HEAT, MonteFloor, RoomFormer, CubiCasa5K, Deep Floor Plan, PolyWorld, FFL and HiSup [27][29].
- PyMaxflow and potrace GPL status [30][35]. PyPI licences for shapely, networkx, pulp, ortools and simplification [32].

**Inferred (not verified):**
- All runtime numbers.
- All texture-robustness and battlemap-fit judgements.
- The scale-ambiguity argument for texture filters.
- The LSD polarity sign convention.
- The lattice-junction state count and the two-level scheme.
- The lattice-based formulation being a good fit.
- RTV internals beyond the abstract.
- `grabCut` as an MRF floor segmenter.
- DeepLSD/HAWP CPU speed at 4000×3000.

## 15. Gaps and limits

- I could not read PDFs; the paper details above come from abstract pages and READMEs.
- **Liu et al. 2017 is not on arXiv.** An early attempt to fetch an arXiv ID for it returned an unrelated paper, so it is cited from the CVF page [26].
- **Not researched:** anime/manga line-art extractors; Dungeondraft, Dungeon Alchemist and Foundry importers beyond what the repo already summarised; Macé et al. 2010; Weidner/Zhou–Neumann orthogonalisation; Felzenszwalb in skimage (only the RAG module was checked).
- **Licences not verified:** BIPED dataset, HED weights, DexiNed ONNX weights beyond the zoo's MIT note, HiSup weights, the RTV Python port, and whether PuLP bundles a solver.
- **Runtime:** no code was run, so all runtime claims are estimates.

## References

1. OpenCV 5.x docs and release notes (module list, new DNN engine, `linearAssignment`, Oklab): https://docs.opencv.org/5.x/
2. OpenCV 5.x `imgproc.hpp` (LSD class and licence note, oriented lines, `width`, defaults; `grabCut`, `watershed`, `pyrMeanShiftFiltering`, `bilateralFilter`): https://github.com/opencv/opencv/blob/5.x/modules/imgproc/include/opencv2/imgproc.hpp. Also `photo.hpp` (`edgePreservingFilter`, `fastNlMeansDenoisingColored`) and `core.hpp` (`kmeans`) in the same repo.
3. opencv_contrib issue on LSD licence: https://github.com/opencv/opencv_contrib/issues/2524
4. MIT-licensed NFA code: https://github.com/rafael-grompone-von-gioi/binomial_nfa
5. IPOL LSD article (AGPL-3.0-or-later metadata): https://www.ipol.im/pub/art/2012/gjmr-lsd/
6. OpenCV 5.x `geometry` module: https://github.com/opencv/opencv/blob/5.x/modules/geometry/include/opencv2/geometry/2d.hpp (`approxPolyDP` l.330, `approxPolyN` l.354, `Subdiv2D` l.38, `fitLine` l.747) and https://github.com/opencv/opencv/blob/5.x/modules/geometry/include/opencv2/geometry/mst.hpp (`buildMST` l.58)
7. PyPI wheels: https://pypi.org/project/opencv-python-headless/ and https://pypi.org/project/opencv-contrib-python-headless/
8. OpenCV contrib ximgproc: https://docs.opencv.org/5.x/extra_modules/ximgproc_edge.html (structured forests), https://docs.opencv.org/5.x/extra_modules/ximgproc_segmentation.html (graph segmentation, selective search), headers at https://github.com/opencv/opencv_contrib/tree/5.x/modules/ximgproc/include/opencv2/ximgproc (`l0Smooth`, `rollingGuidanceFilter`, `bilateralTextureFilter`, `anisotropicDiffusion`, `guidedFilter`, `EdgeDrawing`, `FastLineDetector`, `thinning`)
9. RTV project page: https://www.cse.cuhk.edu.hk/leojia/projects/texturesep/
10. L0 gradient minimization: https://www.cse.cuhk.edu.hk/~leojia/projects/L0smoothing/index.html
11. Rolling Guidance Filter: https://www.cse.cuhk.edu.hk/leojia/projects/rollguidance/
12. RTV Python port: https://github.com/guchengxi1994/RTV-in-Python
13. OpenCV 5.x DexiNed sample: https://github.com/opencv/opencv/blob/5.x/samples/dnn/edge_detection.py and https://github.com/opencv/opencv/blob/5.x/samples/dnn/models.yml
14. OpenCV Zoo (edge detection DexiNed README; repo is Apache-2.0, model dir MIT): https://github.com/opencv/opencv_zoo
15. DexiNed: https://arxiv.org/abs/2112.02250 ; https://github.com/xavysp/DexiNed
16. TEED: https://arxiv.org/abs/2308.06468 ; https://github.com/xavysp/TEED
17. PiDiNet licence: https://github.com/hellozhuo/pidinet/blob/master/LICENSE
18. HED https://github.com/s9xie/hed ; RCF https://github.com/yun-liu/RCF (licence text: CC BY-NC-SA 4.0)
19. Structured Edges code and Microsoft Research licence: https://github.com/pdollar/edges/blob/master/license.txt
20. L-CNN: https://arxiv.org/abs/1905.03246 ; https://github.com/zhou13/lcnn
21. HAWP: https://arxiv.org/abs/2003.01663 ; HAWPv3 https://arxiv.org/abs/2210.12971 ; https://github.com/cherubicXN/hawp
22. LETR: https://arxiv.org/abs/2101.01909 ; https://github.com/mlpc-ucsd/LETR
23. DeepLSD: https://arxiv.org/abs/2212.07766 ; https://github.com/cvg/DeepLSD
24. SOLD2: https://arxiv.org/abs/2104.03362 ; https://github.com/cvg/SOLD2
25. ELSDc: https://github.com/viorik/ELSDc (AGPL-3.0)
26. Liu et al., Raster-to-Vector (ICCV 2017): https://openaccess.thecvf.com/content_iccv_2017/html/Liu_Raster-To-Vector_Revisiting_Floorplan_ICCV_2017_paper.html ; code: https://github.com/art-programmer/FloorplanTransformation (`pytorch/IP.py`, `pytorch/utils.py`)
27. Floor-plan and reconstruction papers/repos: Floor-SP https://arxiv.org/abs/1908.06702 ; HEAT https://arxiv.org/abs/2111.15143 and https://github.com/woodfrog/heat/blob/master/LICENSE ; RoomFormer https://arxiv.org/abs/2211.15658 and https://github.com/ywyue/RoomFormer ; MonteFloor https://arxiv.org/abs/2103.11161 ; CubiCasa5K https://arxiv.org/abs/1904.01920 and https://github.com/CubiCasa/CubiCasa5k ; Deep Floor Plan https://arxiv.org/abs/1908.11025 and https://github.com/zlzeng/DeepFloorplan (GPL-3.0)
28. Classical floor-plan analysis: Ahmed et al. 2011 https://www.dfki.de/fileadmin/user_upload/import/5675_4520a864.pdf (IEEE: https://ieeexplore.ieee.org/document/6065434) ; de las Heras et al. 2014 https://link.springer.com/article/10.1007/s10032-013-0215-2
29. Polygonisation: PolyWorld https://arxiv.org/abs/2111.15491 (licence: https://github.com/zorzi-s/PolyWorldPretrainedNetwork) ; Frame Field Learning https://arxiv.org/abs/2004.14875 ; HiSup https://arxiv.org/abs/2208.00609
30. potrace (GPL; Potrace Professional for proprietary use): https://potrace.sourceforge.net/
31. DP vs Visvalingam–Whyatt (secondary): https://www.cartographic-design.com/automated-cartographic-design-fundamentals/generalization-and-simplification/ and https://vector-tile.com/automated-generation-pipelines-with-tippecanoe/geometry-simplification-algorithms/visvalingam-vs-douglas-peucker-in-tile-generation/
32. PyPI metadata: https://pypi.org/project/shapely/ , https://pypi.org/project/simplification/ , https://pypi.org/project/pulp/ , https://pypi.org/project/ortools/ , https://pypi.org/project/networkx/ , https://pypi.org/project/scikit-image/ , https://pypi.org/project/scipy/
33. scikit-image `skimage.graph`: https://scikit-image.org/docs/stable/api/skimage.graph.html
34. Prior art: https://github.com/evolJoaoBento/slabforge ; https://github.com/ThreeHats/auto-wall ; https://github.com/DimitroffVodka/foundry-auto-wall
35. PyMaxflow (GPL, must cite BOYKOV04): https://pmneila.github.io/PyMaxflow/ ; https://pypi.org/project/PyMaxflow/
36. Level-line Guided Edge Drawing: https://arxiv.org/abs/2305.05883 (title only)
37. Local repo: `C:\Repos\Personal\enrich-uvtt\src\enrich_uvtt\wall_detect.py` (`_floor_mask`, `_floor_walls`, `paired_edges`), `wall_cleanup.py`, `portals.py`, `grid.py` (signatures), `pyproject.toml`
38. Local prior research: `C:\Repos\Personal\enrich-uvtt\.scratch\battlemat-to-uvtt\research\detection-approaches.md` and the AutoWall review in the Copilot session-state folder
