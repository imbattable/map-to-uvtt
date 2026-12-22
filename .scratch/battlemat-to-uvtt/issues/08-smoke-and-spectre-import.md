# How Smoke & Spectre imports UVTT

Type: research
Status: resolved

## Question

How does Owlbear Rodeo's Smoke & Spectre! extension import a UVTT file? Which fields does it read for the grid, walls, portals (doors vs. windows, open/closed), and lights (range, intensity, colour, ambient/environment); what coordinate and colour formats does it expect; and which image formats and sizes does it accept? Where does it differ from Foundry's Universal Battlemap Importer as described in the [UVTT format findings](../research/uvtt-format-capabilities.md), and what must an export do to work in both?

## Answer

Smoke & Spectre! v5.0.5 ([findings](../research/smoke-and-spectre-import.md)) has two paths: "Scene" (new OBR scene from the embedded image) and "UVTT" (align walls to a map already in the scene).
- Grid: uses `pixels_per_grid` as image DPI and resamples the image to `map_size × ppg`; ignores `map_origin` (Scene path); square only, no grid type/scale set.
- Walls: `line_of_sight` and `objects_line_of_sight` both become full blocking walls; at least one must be non-empty.
- Portals: `bounds` → door; `closed: false` → open door (Scene) or forced closed (align). Never a window.
- Lights: `range` is read as distance units (ft), int-truncated → torches ~5× too small on 5 ft grids; `intensity` → falloff (0–10); colour, shadows, `environment` ignored.
- Image: any browser-decodable base64 (PNG/JPEG/WebP), re-encoded to WebP q0.8; OBR limits 25 MB / 67 MP (free).
- Both: always write all arrays incl. `objects_line_of_sight: []`, origin 0,0, exact integer ppg and image size, 2-point portal bounds, range in squares, `ffRRGGBB` colour, PNG/WebP ≤ 25 MB, ≤ 11000 px edge.
