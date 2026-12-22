# UVTT format: what walls, portals, and lights can express

Type: research
Status: resolved

## Question

What does the UVTT format (`.dd2vtt` / `.uvtt`, current versions) let us express for the grid, walls, portals, and lights, and which of those fields does Foundry's Universal Battlemap Importer actually read? Cover: required vs. optional fields, coordinate units, whether doors and windows can be distinguished, light properties (range, intensity, colour, shadows), the environment/ambient light fields, and how the battlemat image is embedded.

## Answer

- UVTT is one JSON object; all coordinates/sizes are floats in **grid units** (pixel = (v − `map_origin`) × `pixels_per_grid`). No formal spec exists; Arkenforge's field list is the de-facto reference.
- **Grid**: `resolution.{map_origin, map_size, pixels_per_grid}` only — square grids; no hex/grid-type field.
- **Walls**: `line_of_sight` = list of point polylines, no per-wall properties. Optional `objects_line_of_sight` (format 0.3) is ignored by Foundry's default import path.
- **Portals**: `position`, `bounds` (2 endpoints), `rotation` (rad), `closed`, `freestanding`. Door vs. window is expressible **only** via `closed` (true → door, false → window). Foundry reads only `bounds` + `closed`; no open/locked/secret state.
- **Lights**: `position`, `range` (grid units), `intensity`, `color` (`AARRGGBB`, e.g. `ffFFEFCF`), `shadows`. Foundry: dim = range × system grid distance, bright = dim/2, alpha = 0.05 × intensity, colour alpha dropped, `shadows` ignored.
- **Environment**: `baked_lighting` (bool), `ambient_light` (AARRGGBB) — Foundry ignores both.
- **Image**: base64 raster in `image` (PNG/WebP; Dungeondraft also emits JPEG). Foundry sniffs magic bytes and mislabels Exif JPEG as PNG → emit PNG or WebP sized `map_size × ppg`.
- Foundry needs `line_of_sight`, `portals`, `lights` arrays present; ignores `format`; drops features outside the map rectangle.

[findings](../research/uvtt-format-capabilities.md)
