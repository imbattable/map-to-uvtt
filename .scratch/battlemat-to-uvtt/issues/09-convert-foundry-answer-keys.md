# Convert Foundry scenes into benchmark answer keys

Type: task
Status: resolved
Blocked by: 04

## Question

Turn the two Zeitgeist Foundry scenes (`benchmark/core/02-painted-interior-sixth-facet/` and `benchmark/core/04-outdoor-lake-tower/`, each with a `scene.foundry.json`) into UVTT answer keys with a small throwaway script. See [benchmark/manifest.md](../../../benchmark/manifest.md). Steps:

- Map Foundry walls, doors, windows, and lights to UVTT fields as described in the [UVTT format findings](../research/uvtt-format-capabilities.md). Subtract the scene padding offset (`ceil(size × padding / grid) × grid` on each axis) and divide by the grid size.
- Lake Tower: keep only ground-floor walls (level `defaultLevel0000`, or walls listing it among several levels), and drop tree-trunk walls (limited-sight walls standing alone outside the building).
- Doors are invisible on the base image: Foundry draws `*-door.webp` along each door wall. Stamp that texture onto a copy of the image along each closed door segment so the doors are visible to detectors.
- Check each converted key by overlaying it on the image, and record anything the key lacks.

AFK.

## Answer

Both scenes are converted. The script is [convert_foundry_keys.py](../assets/convert_foundry_keys.py) (throwaway, needs Pillow, run from the repo root). Each map folder now has three files, all git-ignored:

- `answer-key.uvtt`: the key, with the door-stamped image embedded.
- `<image>-doors.webp`: the base image with closed doors drawn on. **Detectors run on this image**, not the original.
- `answer-key-overlay.png`: the key drawn over the image, for checking.

| Map | Padding offset (px) | Grid | Walls | Doors | Windows | Lights | Other |
|---|---|---|---|---|---|---|---|
| The Sixth Facet | (750, 600) | 20 × 15 @ 150 px | 22 | 5 | 1 | 10: hearth, 6 torches, 3 candles | none |
| Lake Tower, ground floor | (900, 800) | 36 × 30 @ 100 px | 50 | 2 (front door is double) | 3 | 4 torches | 3 rails in `objects_line_of_sight`; 40 trunk walls dropped |

How Foundry fields became UVTT fields:

- **Walls**: each Foundry wall becomes a 2-point `line_of_sight` polyline. Segments are not joined into longer polylines, so scoring must compare segments, not polylines.
- **Ground floor**: walls and lights whose `levels` include `defaultLevel0000`. Every Lake Tower wall and light also has a `flags.recipe.kind` (`wall`/`trunk`/`rail`/`door`/`window`/`secret`) and a level name, so filtering is exact rather than heuristic. Trunks are dropped. Railings around the stair hole block movement but not sight, so they go into `objects_line_of_sight`, which the importers ignore. The one secret door is in the basement, so it is excluded anyway.
- **Portals**: doors (`door: 1`) become `closed: true` portals and windows (`recipe.kind: window`, sight PROXIMITY) become `closed: false`. `bounds` is the wall segment, `position` its midpoint, and `rotation` its angle.
- **Lights**: `range = dim / grid.distance`: torch 8, candle 2, hearth 6 grid units. Foundry's bright radius (half of dim) is lost. `intensity = alpha / 0.05`, the inverse of the Foundry importer's formula, and colour is `ff` + RGB. Score lights on **position**; range, intensity and colour only reflect one author's choices.
- **Door stamps**: approximate Foundry's door rendering. The texture is stretched to the segment's length, keeps its native height (texture grid size equals scene grid size on both maps), is centred on the wall line, and rotated to the wall's angle. Double doors are drawn as two mirrored leaves meeting in the middle. This visibly matches the gaps in the wall art.

Checked by overlay: every point and light falls inside the image, and walls, doors, windows and torches sit on the painted features.

What the keys lack or get slightly wrong (known gaps for scoring):

- **Lake Tower lights**: only 4 on the ground floor, not 9. The manifest's 9 counted every floor; it is now corrected.
- **Lake Tower interior wall and kitchen door**: about 12 px (0.12 grid) right of the painted wall. Scoring tolerance must absorb at least this.
- **Wall placement**: Foundry walls follow the author's line through thick walls (the tower's circle is a polygon roughly along the inner face), not a strict centreline. This matters when the wall-geometry rules are decided.
- **Sixth Facet window**: painted into the base art, so it needs no stamp. Lake Tower windows are gaps in the stone wall with no glass drawn.
- **Not in any key**: the spiral staircase, furniture, the tree canopies (overhead Foundry tiles absent from the base image), and the ambient/daylight setting (the Lake Tower scene uses Foundry global light).
