# Benchmark set

Battlemats with an answer key (ground-truth grid, walls, portals, lights) used to compare detection approaches. Map files are git-ignored because no licence allows redistribution; only this manifest is committed. Candidate research: [benchmark-sources.md](../.scratch/battlemat-to-uvtt/research/benchmark-sources.md).

## Layout

- `core/`: the five maps every detection approach is scored on.
- `extra/`: more maps with answer keys, used for more light coverage.
- `generator/`: Delvework Quickmap output (one clean procedural style), scored **separately** from `core/` so it can't inflate results.
- `_sources/`: selected original downloads for local use, not installed modules. Fish Camp's scene is in the Forgotten Adventures `packs/maps` compendium, not the loose scene exports.

Scoring rules: lights are scored only on maps whose answer key has lights. Answer keys cover only walls, portals and lights a GM would expect: no tree-trunk walls and no walls from other floors.

## Core

| # | Slot | Map | Source | Art style | Grid drawn? | px/grid | Answer key | Licence |
|---|---|---|---|---|---|---|---|---|
| 01 | Dungeon | The Weeping Crypt | [Delvework Sampler, Cabin Circuit](https://cabincircuit.itch.io/delvework-sampler) | procedural, textured | gridded + gridless JPG | 70 (key image 50) | shipped `.dd2vtt`: 79 walls, 11 doors, no lights | use in games; no redistribution |
| 02 | Painted interior | The Sixth Facet club (2D) | [Zeitgeist Battlemaps](https://github.com/Zeitcatcher/Zeitgeist-Battlemaps) | hand-painted (FA assets) | gridless | 150 | converted `answer-key.uvtt` (score on `*-doors.webp`): 22 walls, 5 doors, 1 window, 10 lights | non-commercial; FA assets restrict sharing |
| 03 | Cave | The Hollow Deeps | Delvework Sampler, Cabin Circuit | procedural, textured | gridded + gridless JPG | 70 (key image 50) | shipped `.dd2vtt`: 2 cave outlines (383 points), no portals, no lights | use in games; no redistribution |
| 04 | Outdoor with structure | Lake Tower (2D), ground floor | Zeitgeist Battlemaps | hand-painted (FA assets) | gridless | 100 | converted `answer-key.uvtt` (score on `*-doors.webp`; ground floor only, no trees): 50 walls, 2 doors, 3 windows, 4 lights | non-commercial; FA assets restrict sharing |
| 05 | Pixel art, no drawn grid | Bone Crypt | [Tiny Maps Free Sample, zzfadi](https://zzfadi.itch.io/tiny-maps-free-sample) | pixel art | gridless + gridded PNG | 70 | shipped `.dd2vtt`: 36 walls, no portals, 12 lights | see LICENSE.txt; no redistribution |

## Extra

| Map | Source | Answer key |
|---|---|---|
| Guard Room (pixel art) | Tiny Maps Free Sample | shipped `.dd2vtt`: 20 walls, 1 door, 4 lights |

## Generator

| # | Map | Answer key |
|---|---|---|
| 01 | Candlelit Undercroft (dungeon, medium, seed 70506) | shipped `.dd2vtt`: 69 walls, 9 doors, no lights |
| 02 | _to add: a Quickmap cavern_ | |
| 03 | _to add: another Quickmap dungeon in a different look_ | |

Generator maps come from [Delvework Quickmap](https://cabincircuit.itch.io/delvework-quickmap) (Cabin Circuit; caverns and dungeons).
