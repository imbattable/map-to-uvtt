# Smoke & Spectre import check

A manual, recorded check that exports import correctly into Owlbear Rodeo's Smoke & Spectre! extension. It is not automated. Benchmark art is git-ignored and stays local (see `benchmark/manifest.md`).

## When to run

- Whenever export code changes (UVTT building, validator, target handling, light/ambient defaults).
- Before a release.

## Maps

The five core benchmark maps:

1. 01 Weeping Crypt (dungeon)
2. 02 Sixth Facet (painted interior)
3. 03 Hollow Deeps (cave)
4. 04 Lake Tower (outdoor with structure)
5. 05 Bone Crypt (pixel art, no drawn grid)

## Procedure

For each map:

1. Open the map in map-to-uvtt, confirm the grid, run detection, review and sign off every feature category.
2. In the export summary, set the target to **Smoke & Spectre** and download `<stem>-smoke.uvtt`.
3. In Owlbear Rodeo, open Smoke & Spectre! and import the file through its **Scene** path.
4. Check each item below. Windows only need checking on maps that have them (02, 04).

| Check | Pass when |
|---|---|
| Image and grid alignment | The image sits on Owlbear's grid with cells matching the art; no drift or offset at the far corners |
| Walls block | A token cannot see through any imported wall; spot-check the room boundary and a free-standing wall |
| Doors | Doors appear at the right places and open and close |
| Windows | Windows arrive as **open doors** (see-through). The export summary's after-import note says to turn on *Enable Window* in Smoke |
| Default light | A detected light lights a 40 ft radius at the scene's feet per square |

## Recording results

Append one dated line per run to the log below; never edit earlier lines. Use `YYYY-MM-DD`, the commit tested, then each map as `PASS` or `FAIL (note)`:

`YYYY-MM-DD | <commit> | 01 PASS | 02 PASS | 03 PASS | 04 PASS | 05 PASS | tester`

File each failure as a new ticket in `.scratch/battlemat-to-uvtt-build/issues/` and reference its number in the line.

## Results log

<!-- Append new result lines below this line. -->

`2026-11-21 | 29a0b3d | 01 PASS | 02 PASS | 03 PASS | 04 PASS | 05 PASS | aesswein`
