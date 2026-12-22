# UVTT format: what walls, portals, and lights can express

Research for [ticket 01](../issues/01-uvtt-format-capabilities.md). Researched 2026-11-18.

## Sources

| Id | Source | Kind |
|----|--------|------|
| S1 | Arkenforge, "All about Universal VTT files" — https://arkenforge.com/universal-vtt-files/ | Producer/consumer's field list (the de-facto spec; Megasploot never published a formal one) |
| S2 | Foundry Universal Battlemap Importer (`dd-import`) v6.1.1, `ddimport.js` at commit `3c78eb1` — https://github.com/moo-man/FVTT-DD-Import/blob/3c78eb1b640f00b9bc9b3e30382ebbd03ee374ba/ddimport.js | Consumer source code |
| S3 | Same repo, `module.json` / `importer.hbs` — https://github.com/moo-man/FVTT-DD-Import | Consumer source code |
| S4 | Roll20, "Universal Virtual Tabletop (UVTT) Support" — https://help.roll20.net/hc/en-us/articles/41643201127831-Universal-Virtual-Tabletop-UVTT-Support | Consumer docs |
| S5 | PlanarAlly `ddraft.ts` type definitions — https://github.com/Kruptein/PlanarAlly/blob/dev/client/src/game/models/ddraft.ts | Consumer source code |
| S6 | Real Dungeondraft exports found on GitHub: `vampiry.dd2vtt` (format 0.2) https://github.com/MasterCoookie/DND_Dreams/blob/HEAD/D%26D/Mapy/vampiry.dd2vtt and `doors.dd2vtt` (format 0.3) https://github.com/httpedor/Project-Cognoscent/blob/HEAD/Server/doors.dd2vtt | Producer output, inspected locally |

No official Megasploot/Dungeondraft specification page exists; S1 is what Roll20 itself points to as the format reference (S4).

## The format (producer side)

A UVTT file is a single JSON object; `.dd2vtt`, `.df2vtt` and `.uvtt` are the same format with different extensions (S1, S4). Top-level keys (S1, S5, confirmed in S6):

```jsonc
{
  "format": 0.3,                     // version number; real files show 0.2 and 0.3 (S6)
  "resolution": {
    "map_origin": {"x": 0, "y": 0},  // grid units, usually 0
    "map_size":   {"x": 19, "y": 14},// grid units (cells)
    "pixels_per_grid": 72            // int
  },
  "line_of_sight":         [[{"x":..,"y":..}, ...], ...], // walls: array of polylines
  "objects_line_of_sight": [[...], ...],                  // optional; object outlines (0.3 file has it, 0.2 file lacks it)
  "portals": [{
    "position": {"x":..,"y":..},     // centre
    "bounds":   [{"x":..,"y":..}, {"x":..,"y":..}], // the two endpoints
    "rotation": 1.5708,              // radians
    "closed": true,
    "freestanding": false
  }],
  "environment": {"baked_lighting": true, "ambient_light": "ffffffff"},
  "lights": [{
    "position": {"x":..,"y":..}, "range": 4.0, "intensity": 3.0,
    "color": "ffFFEFCF", "shadows": true
  }],
  "image": "<base64>"
}
```

- **Coordinate units**: every position and size is in grid squares (floats), not pixels (S1). Pixel = (value − `map_origin`) × `pixels_per_grid` (S2 `makeWall`, `GetLights`).
- **Grid**: only `pixels_per_grid` + `map_size`. There is **no grid-type field** — square grids only; hex cannot be expressed (S1 field list; S5).
- **Walls**: `line_of_sight` is a list of polylines (each a list of points). There are no per-wall properties (no height, one-way, terrain, etc.) (S1, S5).
- **Portals (doors vs. windows)**: no explicit `type` field. The only discriminator is `closed` (bool). In Dungeondraft this is driven by the portal's "block light" checkbox (S2's own setting hint: "you can make portals import as windows by unchecking 'block light' in Dungeondraft"). Roll20 reads `closed: true` → door, `closed: false` → window (S4). So doors and windows *can* be distinguished, but only via `closed`. There is no field for open/locked/secret state. `freestanding` marks portals not embedded in a wall (S1).
- **Lights**: `position`, `range` (grid units), `intensity` (float; Dungeondraft emits e.g. 3.0), `color`, `shadows` (bool) (S1, S6). No bright/dim split, no cone/angle, no animation.
- **Colour encoding**: hex string `AARRGGBB` without `#`, e.g. `ffFFEFCF` (alpha first) (S6; consistent with S2 stripping the first two chars).
- **Environment**: `baked_lighting` (bool: lighting already painted into the image) and `ambient_light` (AARRGGBB colour over the whole scene) (S1, S6).
- **Image**: base64-encoded raster in the `image` field, no data-URI prefix (S1). S1 says PNG or WebP, but real Dungeondraft output also embeds JPEG (`/9j/…` in S6). Image pixel size should equal `map_size × pixels_per_grid`.
- **Extra keys** are tolerated: Arkenforge adds `software` and `creator` (S1).

## What Foundry's Universal Battlemap Importer actually reads (S2, v6.1.1, Foundry v14 only per S3)

| Field | Read? | How |
|-------|-------|-----|
| `format` | No | Never inspected. |
| `resolution.pixels_per_grid` | Yes | Scene grid size (unless the GM overrides; may be downscaled to fit an 11000 px canvas limit). |
| `resolution.map_size` | Yes | Scene width/height = `map_size × ppg`; image is redrawn to that size when WebP conversion is on. |
| `resolution.map_origin` | Yes | Subtracted from every wall/door/light coordinate; also used for the in-map bounds check. |
| `line_of_sight` | Yes | Each consecutive point pair → one Foundry wall (default: blocks movement + sight + light). Polylines whose endpoints coincide with another polyline are joined. Segments with **both** endpoints outside the map rectangle are dropped. Short (<0.3 grid) segments are thinned by the "fidelity" slider; "offset" nudges cave-like walls. |
| `objects_line_of_sight` | Effectively no | Only merged into walls in the legacy multi-file stitch modes (grid/vertical/horizontal) when "objectWalls" is ticked. The default single-file/levels path ignores it. |
| `portals[].bounds` | Yes | `bounds[0]`→`bounds[1]` becomes the door wall segment. Only the first two points are used. |
| `portals[].closed` | Yes | `true` → door (`door: 1`, normal sight/light). `false` → **window**: not a door (unless the world setting "Openable Windows" is on), and sight/light are PROXIMITY with threshold 10 and attenuation. |
| `portals[].position`, `rotation`, `freestanding` | No | Ignored. |
| `lights[].position` | Yes | Converted to pixels; lights outside the map rectangle are dropped. |
| `lights[].range` | Yes | `dim = range × game.system.grid.distance` (e.g. 4 squares × 5 ft = 20 ft); `bright = dim / 2`. |
| `lights[].intensity` | Yes | `alpha = 0.05 × intensity` (so intensity 3 → alpha 0.15). |
| `lights[].color` | Yes | `"#" + color.substring(2)` — expects AARRGGBB, alpha discarded. A `#RRGGBB` or `RRGGBB` value would be mangled. |
| `lights[].shadows` | No | Ignored; angle always 360. |
| `environment.*` | No | Only copied into an intermediate object in legacy stitch mode; never applied to the scene (no darkness/ambient set). |
| `image` | Yes | Base64-decoded and uploaded. Type sniffed from magic bytes: `\x89PNG` → png, `RIFF` → webp, `FF D8 FF E0` (JFIF) → jpeg; anything else (incl. Exif JPEG `FF D8 FF E1`) is labelled `.png`. |

Robustness notes from the code (S2):
- `line_of_sight`, `portals` and `lights` must be present arrays (they are iterated without null checks). Each wall polyline must be non-empty (the code indexes `wallSet[wallSet.length - 1]`).
- The importer's file picker accepts `.dd2vtt`, `.df2vtt`, `.uvtt` (S3 `importer.hbs`).
- The custom-PPG form field is named `defaultCustomPixelsPerGrid` while the code reads `customPixelsPerGrid`, so the override appears broken; don't rely on it — write the correct `pixels_per_grid`.

## Other consumers (for comparison)

- **Roll20** (native, S4): reads walls, portals (`closed` → door/window), lights (position, colour, range, intensity), grid resolution, and maps `objects_line_of_sight` to movement-blocking, sight-transparent barriers.
- **PlanarAlly** (S5): typed all fields but notes `environment` is "not supported atm".

## Implications for enrich-uvtt

- Emit: `format` 0.3, `resolution` (origin 0,0; `map_size` = image px / ppg; integer ppg), `line_of_sight`, `portals`, `lights`, `environment`, `image`. Include `objects_line_of_sight: []` for completeness.
- The **grid** must be square; hex battlemats cannot be represented.
- **Portals**: door vs. window is expressible only as `closed: true` / `false`. Always write both `bounds` endpoints (that's what Foundry uses) plus a consistent `position` (midpoint) and `rotation` (radians) for other consumers.
- **Lights**: only `range` (grid units), `intensity`, `color` and `shadows` exist. In Foundry, range drives dim radius (bright = half), intensity only drives alpha, shadows is ignored. Write colour as `ffRRGGBB`.
- **Environment/ambient**: worth setting `baked_lighting: true` (painted battlemats usually have baked lighting) and `ambient_light: "ffffffff"`, but Foundry ignores both.
- **Image**: embed PNG or WebP base64 (safe in every importer); avoid Exif JPEG because Foundry will mislabel it. Image dimensions should equal `map_size × pixels_per_grid`.
- Keep all features inside the `map_origin`…`map_origin + map_size` rectangle, or Foundry drops them.
