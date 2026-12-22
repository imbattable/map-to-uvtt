# Detection approaches for battlemat features

Ticket: [03 – Detection approaches](../issues/03-detection-approaches.md). Researched 2026-11-18.

Question: which techniques can realistically produce a **draft** of the **grid**, **walls**, **portals**, and **lights** from a single **battlemat**, judged on art-style robustness, local/offline feasibility, hardware, and cost? Target is an 80–90% useful draft that the **GM** corrects (see [map.md](../map.md) Notes).

## 1. Existing tools (prior art)

| Tool | What it detects | How | Notes |
|---|---|---|---|
| **Auto-Wall** (ThreeHats, MIT, desktop, Python) | Walls, lights; doors only drawn manually | OpenCV Canny edge detection **or** user-picked colour matching (scikit-learn clustering) → contour filtering/merging/simplification → wall segments; light detection by brightness threshold + size filter + colour list + merge distance. Exports UVTT. Grid size is *not* detected: the user sets an overlay size which becomes `pixels_per_grid`. | Closest existing analogue to this project; parameter-heavy, per-map tuning via presets. [README](https://github.com/ThreeHats/auto-wall) |
| **foundry-auto-wall** (DimitroffVodka, Foundry module, pure JS) | Walls | Re-implementation of Auto-Wall idea. Outline tracing gives *two parallel walls* for thick ink; a "Single Wall (centerline)" mode skeletonises to a 1-px medial axis, with *Despeckle* (drop small blobs, e.g. floor stipple) or *Wall Fill* (close hollow double-stroked walls). Notes organic caves skeletonise into branches, so outline mode is better there. Presets incl. "Hand-drawn B&W (grid)" and an "Auto" preset picker. | Documents the key practical pitfalls for classical wall extraction. [README](https://github.com/DimitroffVodka/foundry-auto-wall) |
| **AutoGrid** (MrPrimate, MIT, Foundry module, forked from DDB Importer) | Square grid size + offset | Per-row/column line-response projections → autocorrelation with harmonic suppression → sub-pixel parabolic peak → phase search; a template scan ("high at P, P+W, P+2W…") resists harmonics; 3×3 tile consensus handles grids visible only in parts of the image; confidence = peak prominence. Explicitly no LLMs. Square only. | Directly reusable algorithm design for grid detection. [README](https://github.com/MrPrimate/auto-grid), [GridDetector.ts](https://raw.githubusercontent.com/MrPrimate/auto-grid/main/src/GridDetector.ts) |
| **Wall-Maker** (LesosAI, Foundry module) | Walls | Edge detection ("pattern recognition") per release notes. | Little technical detail published. [Releases](https://github.com/LesosAI/Wall-Maker/releases) |
| **battlemap-pipeline** (d-kreitzer) | – | *Generates* maps from assets with walls/doors/lights already placed; not detection from an existing image. Repo now returns 404. | Not applicable to detection. (search snippet only) |

Takeaway: every existing battlemat tool found is **classical CV + manual correction**; none uses ML for walls/portals. No tool detects **portals** automatically, nor **hex** grids.

## 2. Classical computer vision

**Grid.** Periodicity analysis is robust and cheap: projections + autocorrelation/template scan (AutoGrid above), or 2D FFT peaks. Hex grids produce lines at 0°/60°/120° (or 30°/90°/150°); the same projection/autocorrelation can be run along those three orientations, or 2D-FFT peaks read off at 60° spacing – no existing implementation found, so it's a small custom build. Many commercial battlemats are **gridless**: then the only signals are image size vs. common sizes (e.g. 70/100/140/200/256 px per grid; `pixels_per_grid` × `map_size` must equal image dimensions exactly — [uvtt-exporter brief](https://github.com/arrowedisgaming/uvtt-exporter/blob/master/docs/technical-brief.md), [dd2vtt format](https://github-wiki-see.page/m/Imagix/uvtt2fgu/wiki/Dungeondraft-.dd2vtt-file-format)), a filename hint like `30x20`, or GM input.
- Quality: high on drawn grids; fails gracefully (low confidence) on gridless maps. Local, CPU, milliseconds–seconds, free.

**Walls.** Threshold/colour mask → morphology → skeletonise or contour → line simplification (Douglas–Peucker) / segment fitting (OpenCV `HoughLinesP`, `LineSegmentDetector` — [OpenCV feature docs](https://docs.opencv.org/3.4.0/dd/d1a/group__imgproc__feature.html)).
- Quality: good on clean line-art / high-contrast dungeon maps (black walls, white floors); poor on painterly, textured, outdoor, or photoreal battlemats, where edges come from floor tiles, furniture, foliage and shadows. Needs per-style tuning (both auto-wall tools rely on presets).
- Local, CPU, free.

**Portals.** No classical tool attempts it. Heuristics possible: gaps in a wall line of ~1 grid cell width; small rectangles bridging two wall ends. Fragile across styles.

**Lights.** Brightness/colour blobs (HSV warm-hue + high V) with size limits and merging (Auto-Wall's approach). Works for glowing torches/braziers drawn with light halos; misses unlit sconces, gives false positives on lava, water glints, gold.

## 3. ML segmentation and detection

**Floorplan parsing (closest academic domain).**
- *Raster-to-Vector* (Liu et al., ICCV 2017): CNN predicts junction heatmaps + primitives, integer programming assembles vector walls/doors/windows; ~90% precision/recall on real-estate floorplans. [repo](https://github.com/art-programmer/FloorplanTransformation)
- *DeepFloorplan* (Zeng et al., ICCV 2019): multi-task net for room-boundary (wall/door/window) and room-type with boundary-guided attention. [repo](https://github.com/zlzeng/DeepFloorplan), [paper](https://arxiv.org/abs/1908.11025)
- *CubiCasa5K* (2019): 5,000 floorplans, 80+ categories as SVG polygons; multi-task model segments walls and openings (doors/windows). Licence **CC BY-NC 4.0** — fine for a personal tool, not for a commercial release. [repo](https://github.com/CubiCasa/CubiCasa5k), [paper](https://arxiv.org/abs/1904.01920), [LICENSE](https://github.com/CubiCasa/CubiCasa5k/blob/master/LICENSE)
- Fit: architectural floorplans are clean line drawings; fantasy battlemats are painted top-down art with textures, furniture and lighting. Expect a large domain gap — these models are useful as **architecture references / pretraining**, not out-of-the-box.

**Promptable / open-vocabulary segmentation.**
- *SAM 2*: automatic mask generator segments "everything" but has no semantics; sizes 39M–224M params (tiny→large). [SAM 2 README](https://github.com/IDEA-Research/Grounded-SAM-2/blob/main/SAM2_README.md)
- *SAM 3* (Meta, Nov 2025): text-prompted, exhaustively segments all instances of a concept ("door", "torch", "wall"); 848M params, GPU; supports fine-tuning; SAM licence. [repo](https://github.com/facebookresearch/sam3)
- *Grounding DINO / Florence-2 + SAM 2* pipelines: text → boxes → masks. [florence2-sam2](https://github.com/MjdMahasneh/florance2-sam2)
- Fit: plausible for **portals** and **lights** (discrete objects: "wooden door", "brazier", "torch") and possibly floor/"walkable area" masks from which walls are the boundary. Thin walls as a concept are less natural for object-centric models. Local on a consumer GPU (~8–16 GB VRAM for SAM 3); CPU possible but slow. Free.

**Trainable detectors/segmenters.** Ultralytics YOLO11 supports detection, instance segmentation and oriented boxes (OBB), from 2.6M params (CPU-friendly). [YOLO11 docs](https://docs.ultralytics.com/models/yolo11/), [repo](https://github.com/ultralytics/yolo11). A YOLO11-OBB model for doors/windows/light sources would be fast and local, but needs **labelled battlemats**. No public battlemat wall/door dataset was found.
- **Data opportunity:** Dungeondraft `.dd2vtt` exports embed the image *and* its walls (`line_of_sight`), portals and lights in grid units ([format](https://github-wiki-see.page/m/Imagix/uvtt2fgu/wiki/Dungeondraft-.dd2vtt-file-format)). Any UVTT files the GM already owns (or creates in Dungeondraft) are free ground truth — for the **benchmark set** and for fine-tuning — though biased toward the Dungeondraft art style.

## 4. Vision-LLMs

- *Gemini* (2.5+) is trained for detection and segmentation: returns `box_2d` as `[ymin,xmin,ymax,xmax]` normalised to 0–1000, plus per-object masks (base64 PNG probability maps). [Gemini image understanding](https://aistudio.google.com/docs/image-understanding), [bbox docs](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/bounding-box-detection)
- *Qwen2.5-VL / Qwen3-VL* output grounded boxes/points in absolute pixel coordinates of the resized input and run locally via Ollama (7–8B ≈ 6 GB download). [Qwen VL locally](https://www.promptquorum.com/local-llms/run-qwen-vl-locally-2026), [Qwen2.5-VL grounding](https://deepwiki.com/jzh15/Qwen2.5-VL/8.2-object-detection-and-grounding)
- Limits: VLMs are weak at precise geometry with thin, close or overlapping lines (BlindTest: average 58% on trivially simple line/circle tasks). [Vision language models are blind](https://arxiv.org/abs/2407.06581). The 0–1000 coordinate grid also caps precision (~5 px on a 5000-px map) and images are downscaled internally. SAM 3's own benchmark shows Gemini 2.5 far below SAM 3 on exhaustive concept segmentation (cgF1 13.0 vs 54.1). [SAM 3](https://github.com/facebookresearch/sam3)
- Fit: **poor for walls** (precise polylines), **reasonable for coarse localisation + labelling** of portals and lights ("list every door with its box; classify each light source as torch/brazier/fireplace"), and good for semantic checks (indoor vs outdoor, has grid?, square vs hex). Cloud models cost per call and need internet; local Qwen-VL needs ~8 GB+ VRAM and is less accurate.

## 5. Hybrids

- **Classical grid + classical walls + VLM/SAM 3 objects**: periodicity for grid; mask/skeleton for walls; open-vocabulary detector for portals and lights; then snap portals onto the nearest wall and cut the wall at the portal. Each feature category uses its best-suited technique.
- **Grid as a prior for everything**: once `pixels_per_grid` is known, walls can be snapped to grid lines/half-cells, portals are ~1 cell wide, lights sit in cells — strong cleanup constraints regardless of detector.
- **Tiling**: battlemats are often 3000–10000 px; ML/VLM detectors should run on overlapping tiles (one or a few grid cells of overlap) and merge, as AutoGrid does for grid detection.
- **SAM 2 as refinement**: use a coarse VLM/YOLO box as a prompt and SAM 2 for a precise mask.

## 6. Comparison

| Approach | Grid | Walls | Portals | Lights | Art-style robustness | Local/offline | Hardware | Cost |
|---|---|---|---|---|---|---|---|---|
| Classical CV | **Strong** (drawn grids, square; hex = custom) | Good on line-art, weak on painterly | Weak heuristics | OK for glowing sources | Low–medium, needs presets | Yes | CPU | Free |
| Floorplan nets (CubiCasa, DeepFloorplan) | – | Medium after fine-tune | Medium after fine-tune | – | Low without battlemat data | Yes | GPU for training | Free (NC licence) |
| SAM 3 / Grounded-SAM | – | Uncertain (floor mask → boundary) | **Promising** | **Promising** | Medium–high (open-vocab) | Yes | GPU 8–16 GB | Free |
| YOLO11 fine-tuned | – | Possible as seg | Strong if trained | Strong if trained | Depends on training data | Yes | CPU inference; GPU to train | Free + labelling effort |
| Vision-LLM (Gemini; Qwen-VL local) | Classification only (type, gridless?) | Poor | Medium (coarse boxes) | Medium (boxes + kind) | **High** semantic robustness | Cloud, or local with VRAM | API / 8 GB+ GPU | Per-call (cloud) |

## 7. Recommended shortlist for the prototype bake-off

1. **Classical baseline (all categories)** — AutoGrid-style periodicity for grid (+ hex extension), mask → skeleton/centerline → segment simplification for walls (learn from Auto-Wall / foundry-auto-wall pitfalls), gap heuristics for portals, warm-bright blob detection for lights. CPU-only, no training; sets the bar.
2. **Hybrid: classical grid + walls, SAM 3 text prompts for portals and lights** — open-vocabulary, local on a consumer GPU, no training; portals snapped onto classical walls.
3. **Hybrid: classical grid + walls, vision-LLM (Gemini; Qwen-VL as the local option) for portals and lights** — tiled, grid-aware prompts; tests whether semantic robustness beats SAM 3 for discrete objects despite coarse coordinates.

Deferred: fine-tuning YOLO11/floorplan nets on Dungeondraft `.dd2vtt` exports — revisit if the bake-off shows that zero-shot portal/light detection or classical walls fall short of the 80–90% draft goal.
