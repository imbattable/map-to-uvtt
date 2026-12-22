# Assemble the benchmark set

Type: task
Status: resolved
Blocked by: 01

## Question

Gather a few battlemats in varied art styles (dungeon, building interior, cave, outdoor with structures; square grids only, see [Hex grids in UVTT and the Foundry importer](02-hex-grid-support.md)), including some with no drawn grid. Each needs hand-labelled ground truth in UVTT form (grid, walls, portals, lights). Use Dungeondraft `.dd2vtt` exports where possible, since they carry authoritative ground truth. Add non-Dungeondraft art so the set isn't biased toward one style. Record each map's source and licence, and where the set lives. This is HITL: the GM picks the maps and checks the labels.

## Progress

Decided with the GM: six maps; picks 1, 2, 3, 4 and 6 from the [benchmark sources research](../research/benchmark-sources.md), with pick 5 replaced by a painted interior of the GM's choice. Files go in a git-ignored `benchmark/` folder; [benchmark/manifest.md](../../../benchmark/manifest.md) is committed. Foundry-scene keys are converted by "Convert Foundry scenes into benchmark answer keys"; gaps are filled by "Hand-label benchmark gaps".

## GM checklist

- [ ] 1. Download Free Sample Dungeon (gegeson, itch.io; $0): gridded and gridless image plus `.dd2vtt` → `benchmark/01-dungeon/`
- [ ] 2. Download The Sixth Facet (2D) from the Zeitgeist-Battlemaps GitHub repo: image plus the scene JSON from the module → `benchmark/02-interior/`
- [ ] 3. Download the Delvework Sampler (Cabin Circuit, itch.io; $0); keep The Hollow Deeps gridded and gridless image plus `.dd2vtt` → `benchmark/03-cave/`
- [ ] 4. Download the Fish Camp image (Forgotten Adventures, free) and the scene JSON from the FA_Battlemaps GitHub module → `benchmark/04-outdoor/`
- [ ] 5. Choose a hand-painted interior battlemat you already have or like → `benchmark/05-painted-interior/` (image only)
- [ ] 6. Download Tiny Maps Free Sample (zzfadi, itch.io; $0); keep the Bone Crypt gridless image at 70 px per grid plus `.dd2vtt` → `benchmark/06-gridless/`
- [ ] 7. Fill in the blank manifest cells: grid drawn, px per grid, licence as stated on the download page, files.

## Answer

The benchmark set is in place; see [benchmark/manifest.md](../../../benchmark/manifest.md).

- **Core (5 maps):** The Weeping Crypt (dungeon), The Sixth Facet 2D (painted interior), The Hollow Deeps (cave), Lake Tower 2D ground floor (outdoor), Bone Crypt (pixel art, gridless). Free Sample Dungeon wasn't downloaded; Fish Camp and the separate painted-interior slot were dropped.
- **Extra:** Guard Room (pixel art, with lights). **Generator:** Candlelit Undercroft from Delvework Quickmap, scored separately because its single clean style would inflate results. Adding a cavern and a second dungeon is optional and doesn't block the bake-off.
- **Answer keys:** three core maps ship accurate `.dd2vtt` keys, checked by overlaying them on the art. The two Zeitgeist maps have Foundry scenes, decoded from the module's LevelDB pack into `scene.foundry.json`. Foundry draws their doors from a 150×26 texture along each door wall, so the base image has no visible doors.
- **Scoring rules (GM):** lights are scored only on maps whose key has them (Sixth Facet, Lake Tower, Bone Crypt, Guard Room). Keys exclude tree-trunk walls and walls from other floors.
- **Generator verdict:** Quickmap samples aren't enough on their own (one style, no lights), but are worth keeping as a separate group.
- Hand-labelling isn't needed, so "Hand-label benchmark gaps" is closed.
