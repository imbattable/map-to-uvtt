# How Smoke & Spectre! imports a UVTT file

Research for [ticket 08](../issues/08-smoke-and-spectre-import.md). Researched 2026-11-18. Compares against the Foundry baseline in [uvtt-format-capabilities.md](uvtt-format-capabilities.md).

## Sources

| Id | Source | Kind |
|----|--------|------|
| P1 | Smoke & Spectre! source, `ManuelLovell/smoke` at commit `5b21a71` (2026-10-12, manifest v5.0.5) — https://github.com/ManuelLovell/smoke/tree/5b21a7198ef8d48af22af72c69b612d91e87e5a9 | Importer source code |
| P2 | Owlbear Rodeo extension store page — https://extensions.owlbear.rodeo/smoke (sections "Importing Fog Files", "Using Torchlight", "Using Doors & Windows") | First-party docs |
| P3 | Owlbear Rodeo SDK docs: Light item https://docs.owlbear.rodeo/extensions/reference/items/light/ ; Grid API https://docs.owlbear.rodeo/extensions/apis/scene/grid/ ; SceneUploadBuilder https://docs.owlbear.rodeo/extensions/reference/builders/scene-upload/ | Platform docs |
| P4 | Owlbear Rodeo pricing page — https://www.owlbear.rodeo/pricing (JS-rendered; read via search snapshot crawled 2026-11-17) | Platform limits |
| P5 | `ManuelLovell/smoke-two` at `55a5666` (single "first commit", 2026-08-31) — https://github.com/ManuelLovell/smoke-two | Work-in-progress rewrite; importer files are copies of P1 (only an unused `translateIntensity` helper added). Not the shipped extension. |

`P1/<path>#Lx` below means `https://github.com/ManuelLovell/smoke/blob/5b21a7198ef8d48af22af72c69b612d91e87e5a9/<path>#Lx`.

## Two import paths

The Import page offers three formats: `scene`, `foundry`, `uvtt` (P1/src/components/ImportPage.tsx#L11, #L201-L206). The file picker accepts `.dd2vtt,.ddvtt,.uvtt,.fvtt,.json` (#L179). The file is read as text and `JSON.parse`d; it is **rejected unless** `walls`, `line_of_sight` or `objects_line_of_sight` is a non-empty array (#L13-L29, #L114-L122).

1. **"Scene" (new scene from UVTT)** → `ImportScene` (P1/src/scripts/importUVTT.ts#L133-L196). Creates a brand-new OBR scene with the embedded image as base map plus walls, doors and lights. This is the path a GM uses for a self-contained UVTT file.
2. **"UVTT" (align to an existing map)** → `FogImportEntry` → `ImportUVTT` (#L52-L96, #L199-L252). The map image must already be in the scene; the GM picks it in an "Alignment" dropdown. Only walls/doors/lights are added; `image` is ignored. P2: "It may take some trial and error depending on the DPI of the map… Owlbear's default DPI is 150 per grid unit."

## Field-by-field (shipped v5.0.5)

| UVTT field | "Scene" path (`ImportScene`) | "UVTT" align path (`ImportUVTT`) |
|---|---|---|
| `format` | Ignored | Ignored |
| `resolution.pixels_per_grid` | Used as the uploaded image's `dpi`, so one cell of the image = one OBR grid cell (importUVTT.ts#L178-L181). Also multiplies `map_size` to get the image size (#L166-L167). | Used to convert grid units → pixels (`point × ppg × sceneDpi/mapDpi + offset`) (#L201, importUVTT_Walls.ts#L18-L21). |
| `resolution.map_size` | Image is **resampled** to `map_size × ppg` px (#L166-L175). | Ignored |
| `resolution.map_origin` | **Ignored** (points are `x × gridDpi` with no origin subtraction, #L106) | Subtracted (#L206-L210) |
| `line_of_sight` | Optional (`?.length`). Each polyline → one locked, hidden OBR Curve on the Smoke line layer with `blocking: true, doubleSided: true` (#L101-L130). Vertices kept as-is. | **Required** (`importData.line_of_sight.concat(...)` with no null check, #L236). Each polyline → one Curve; vertices are emitted as duplicated segment pairs and simplified (simplify-js, tolerance 8 px) if >128 points (importUVTT_Walls.ts#L16-L29). |
| `objects_line_of_sight` | Optional. Imported as **ordinary blocking walls**, identical to `line_of_sight` (#L138-L141). | Concatenated into walls (#L236). If the key is **missing**, `concat(undefined)` appends `undefined`, producing an empty Curve (Walls.ts#L16 guards with `?.`). |
| `portals[].bounds` | All points form the door Curve (importUVTT_Doors.ts#L12-L19). | Split into one door per consecutive point pair (#L213-L232). |
| `portals[].closed` | `true` → closed door. `false` → door created **open** (`disabled: true, doorOpen: true`) (Doors.ts#L41-L45). Not a window. | **Ignored — every portal is forced to `closed: true`** (#L226, comment "add doors as regular walls for now"). |
| `portals[].position/rotation/freestanding` | Ignored | Ignored |
| `lights[].position` | `x × gridDpi` (importUVTT_Lights.ts#L25-L28 with `importDpi = gridDpi`, `dpiRatio = 1`) | `x × ppg × dpiRatio + offset` |
| `lights[].range` | Written **verbatim** as the torch's `visionRange` string (Lights.ts#L35). Smoke interprets `visionRange` in **scene distance units**: `parseInt(range) / gridScale × gridDpi` (P1/src/scripts/smokeProcessor.ts#L1338-L1343; `gridScale` = OBR grid scale multiplier, e.g. 5 for "5ft", P1/src/helpers/BSCache.ts#L102-L105). So a UVTT range of 4 squares becomes **4 ft = 0.8 squares** on a default 5 ft grid, and fractional ranges are **truncated** (`parseInt("2.5")` → 2, `"0.5"` → 0). | Same |
| `lights[].intensity` | Clamped to 0–10 and written as `visionFallOff` (Lights.ts#L33, #L56, #L69-L72) → OBR light `falloff` (smokeProcessor.ts#L1171). OBR: falloff 0 = hard edge, 1 = full falloff, >1 even softer (P3 Light). So intensity controls **edge softness**, not brightness. | Same |
| `lights[].color` | **Ignored** (OBR Light items have no colour property, P3 Light) | Ignored |
| `lights[].shadows` | Ignored | Ignored |
| `environment.*` | Ignored | Ignored |
| `image` | `atob()` → Blob (labelled `image/png` regardless) → `createImageBitmap` → drawn on a canvas of `map_size × ppg` → re-encoded as **WebP, quality 0.8** (P1/src/helpers/BSUtilities.ts#L26-L47) → uploaded via `OBR.assets.uploadScenes` with `fogFilled(true)` (#L183-L190). | Ignored |

Each light becomes an invisible 150×150 placeholder image on the PROP layer with `isTorch: true, hasVision: true` (Lights.ts#L14-L38). Torches are rendered as OBR `SECONDARY` lights (smokeProcessor.ts#L1154), i.e. they only reveal what a player's vision also reaches (P3 Light → Dynamic Fog "secondary lighting"; P2 "Using Torchlight").

### Doors and windows

Smoke has a native window concept (`isWindow` metadata: see-through but movement-blocking, drawn dashed; P2 "Using Doors & Windows"; P1/src/helpers/MetadataKeys.ts#L89) but **the importer never sets it**. A UVTT `closed: false` portal therefore becomes an *open door* (Scene path) or a *closed door* (align path) — never a window. Doors are hidden from players by default and can be locked by the GM (P2).

### Grid

`ImportScene` sets no grid type or scale on the new scene (#L183-L187), so OBR's defaults apply (square grid; scale left at the room default, typically "5ft"). OBR supports hex grids (`HEX_VERTICAL` etc., P3 Grid), but the GM must switch it after import; a UVTT carries only square-cell data. OBR's grid DPI (`getDpi`) is the world size of one cell (P3 Grid; 150 by default per P2); Smoke places features at `gridUnits × gridDpi`, so `pixels_per_grid` only matters for scaling the image, and **must be accurate** or the image and walls will not line up.

### Image size limits

- The browser canvas must hold `map_size × ppg` px; if `toBlob` fails the import aborts with "Unable to convert to WebP" (importUVTT.ts#L175-L176). Browsers cap canvas area (notably iOS/Safari much lower than desktop Chrome/Firefox).
- The resulting WebP is uploaded as an OBR asset, so the OBR plan limits apply: image size 25 MB (free/Fledgling) or 50 MB (Bestling) and resolution 67 MP (free/Fledgling) or 144 MP (Bestling) (P4).
- `createImageBitmap` sniffs the actual bytes, so embedded PNG, JPEG or WebP all decode despite the hard-coded `image/png` label (importUVTT.ts#L173). Lossless sources are re-encoded lossy (WebP q 0.8).

## Differences from Foundry's Universal Battlemap Importer

| Topic | Foundry dd-import (baseline) | Smoke & Spectre! ("Scene" path) |
|---|---|---|
| Required arrays | `line_of_sight`, `portals`, `lights` must exist | Only one of `line_of_sight`/`objects_line_of_sight` must be non-empty; align path also needs `line_of_sight` to exist |
| `map_origin` | Subtracted; out-of-map features dropped | Ignored (Scene path); nothing dropped |
| `objects_line_of_sight` | Ignored (default path) | Imported as full blocking walls |
| `closed: false` | Window (proximity sight/light) | Open door (Scene) / closed door (align) |
| Light range | `dim = range × grid distance`, bright = dim/2 | `range` read as *distance units* (ft), truncated to int → far too small at 5 ft/cell |
| Light intensity | `alpha = 0.05 × intensity` | `falloff = clamp(intensity, 0, 10)` (edge softness) |
| Light colour | `#` + last 6 hex chars | Ignored |
| Image | Uploaded as-is (magic-byte type sniff; Exif JPEG mislabelled) | Resampled to `map_size × ppg` and re-encoded WebP q0.8; any browser-decodable format works |
| Size cap | Scene downscaled to fit 11000 px | Browser canvas + OBR 25 MB / 67 MP (free) |

## Compatible with both — export checklist

- [ ] Always write `line_of_sight` (non-empty when there are walls), `portals` and `lights` as arrays, even if empty.
- [ ] Always write `objects_line_of_sight: []` (absent breaks Smoke's align path; non-empty becomes full walls in Smoke but is ignored by Foundry). Put real sight-blocking geometry in `line_of_sight` only.
- [ ] `map_origin` = `{x: 0, y: 0}` (Smoke's Scene path ignores it; Foundry subtracts it).
- [ ] Integer `pixels_per_grid` equal to the actual cell size, and image pixel size exactly `map_size × pixels_per_grid` (both importers rely on it; Smoke resamples to it).
- [ ] Keep all walls, portals and lights inside the map rectangle (Foundry drops outside ones).
- [ ] Portals: two-point `bounds` (Foundry uses only the first two; Smoke's align path splits extra points into extra doors). Doors `closed: true`. Windows `closed: false` is still the best available signal (Foundry → window, Roll20 → window), but expect Smoke to import them as open doors; the GM converts them with "Enable Window".
- [ ] Lights: `range` in grid squares as the format intends; prefer whole numbers (Smoke truncates). Expect Smoke torches to be too small (range read as feet) — the GM must rescale them (or set the OBR grid scale multiplier to 1). Don't try to compensate in the file; it would break Foundry.
- [ ] Lights: `intensity` in a small range (≈0–5); in Smoke it is edge falloff, in Foundry alpha. `color` as `ffRRGGBB` (Foundry needs it; Smoke ignores it).
- [ ] Image: base64 without data-URI prefix; PNG or WebP (works in both; avoid Exif JPEG for Foundry). Keep it ≤ 25 MB after WebP re-encode and ≤ 67 MP (OBR free tier), and ≤ 11000 px per edge to avoid Foundry downscaling.
- [ ] Square grid only; hex must be set by the GM in the VTT after import.
- [ ] `environment` may be written (`baked_lighting: true`, `ambient_light: "ffffffff"`); both importers ignore it.
