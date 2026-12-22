# Detection approaches for battlemat features

Type: research
Status: resolved

## Question

Which techniques can realistically detect the grid (type and pixels-per-grid), walls, portals (doors/windows), and lights from a single battlemat image? Compare classical computer vision, ML segmentation (including pretrained or fine-tunable models and available datasets), vision-LLMs, and hybrids, plus any existing tools or projects that already attempt this. For each, cover expected quality on varied art styles, local/offline feasibility, hardware needs, and cost.

## Answer

No battlemat tool found uses ML: existing tools (Auto-Wall, foundry-auto-wall, AutoGrid) are classical CV plus manual fixes; none auto-detects portals or hex grids.
- Grid: classical periodicity (projections + autocorrelation/template scan, tile consensus) is strong for drawn square grids; hex needs a small custom extension; gridless maps need size heuristics or the GM.
- Walls: classical mask → skeleton/centerline → simplify works on line-art, degrades on painterly art; VLMs are poor at precise lines; floorplan nets (CubiCasa5K, NC licence) face a big domain gap.
- Portals/lights: best served by open-vocabulary detectors (SAM 3, local GPU ~8–16 GB) or vision-LLMs (Gemini cloud; Qwen-VL local) with coarse boxes snapped to walls/grid.
- Dungeondraft `.dd2vtt` exports are free labelled data (image + walls/portals/lights).

Shortlist for the bake-off:
1. Classical baseline for all categories (CPU, no training).
2. Classical grid + walls; SAM 3 text prompts for portals and lights.
3. Classical grid + walls; vision-LLM (Gemini / local Qwen-VL) for portals and lights.

[findings](../research/detection-approaches.md)
