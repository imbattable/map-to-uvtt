# Hex grids in UVTT and the Foundry importer

Research for ticket [02-hex-grid-support](../issues/02-hex-grid-support.md). Researched 2026-11-18.

## Question

Can a UVTT file describe a hex grid, and does Foundry's Universal Battlemap Importer create a hex-grid scene from one? If not, what is the closest supported option, and is hex detection worth doing in v1?

## Short answer

- **No.** The UVTT format has no grid-type field; its grid is implicitly square ("all positions and sizes are in the unit of 'Squares'", `pixels_per_grid` = "number of pixels per square").
- **No.** The importer (dd-import 6.1.1) only ever sets `grid.size` on the new scene. It never sets `grid.type`, so Foundry's default (square) applies.
- **Closest option:** export the hex battlemat as a normal UVTT file with `pixels_per_grid` set to the hex cell size. After import, the GM changes the scene's Grid Type to one of Foundry's four hex types (and fine-tunes with the grid tool). Walls, portals and lights are stored in pixel coordinates, so they stay aligned with the battlemat image regardless of grid type.
- **v1 implication:** hex detection buys little. The UVTT file cannot carry the result, and the GM must set the hex type by hand in Foundry anyway. The only useful hex output would be a pixels-per-grid estimate plus a "set hex type after import" hint. Recommend deferring hex detection, and treating hex battlemats in v1 as "square grid with a GM-entered pixels-per-grid" (or simply not supported).

## Findings

### 1. The UVTT format has no hex concept

The de-facto spec (written up by Arkenforge, one of the format's producers/consumers; the format is by Megasploot, author of Dungeondraft) defines `resolution` as `map_origin`, `map_size` ("size in squares") and `pixels_per_grid` ("int (number of pixels per square)"), and states that "All positions and sizes are in the unit of 'Squares'". It defines no `grid_type` or similar field. [Arkenforge – All about Universal VTT files](https://arkenforge.com/universal-vtt-files/)

A third-party Foundry→UVTT exporter design doc says the same thing: "UVTT assumes square grids. If scene.grid.type is any hex variant, warn the GM … and export anyway (walls/lights still convert; the consumer will re-grid)". This is secondary, but it agrees with the spec. [arrowedisgaming/uvtt-exporter technical brief](https://github.com/arrowedisgaming/uvtt-exporter/blob/master/docs/technical-brief.md)

You can add extra keys to the JSON ("you can add some of your own tags to the file"; Arkenforge adds `software` and `creator`). However, no consumer we checked reads a grid-type key (see §2). [Arkenforge](https://arkenforge.com/universal-vtt-files/)

### 2. The Universal Battlemap Importer always creates square-grid scenes

Source: [moo-man/FVTT-DD-Import `ddimport.js`](https://github.com/moo-man/FVTT-DD-Import/blob/3c78eb1b640f00b9bc9b3e30382ebbd03ee374ba/ddimport.js) at commit `3c78eb1` (master, release 6.1.1, Foundry v14 compatible per [module.json](https://github.com/moo-man/FVTT-DD-Import/blob/3c78eb1b640f00b9bc9b3e30382ebbd03ee374ba/module.json)).

- Current import path `_initializeSceneData` (≈L320–343) builds the scene with `grid : { size: gridSize }` and nothing else for the grid. `gridSize` is either the GM's custom PPI or `files[0].resolution.pixels_per_grid` (≈L249–251), possibly downscaled to fit browser canvas limits (`_computeEffectivePPG`).
- Legacy path `DDImport` (≈L858–893) does the same: `grid: {size : pixelsPerGrid}`.
- A search of the whole file for `hex` and `grid.type`/`type:` on the grid finds no matches. The only UVTT grid fields the importer reads are `resolution.map_origin`, `map_size` and `pixels_per_grid`.
- The import dialog ([importer.hbs](https://github.com/moo-man/FVTT-DD-Import/blob/3c78eb1b640f00b9bc9b3e30382ebbd03ee374ba/importer.hbs)) has a "Set Custom Grid PPI" option (range 50–256) but no grid-type option.
- The only hex mention in the repo's issues is [#52](https://github.com/moo-man/FVTT-DD-Import/issues/52) (closed). It asked for import padding because "the lack of padding makes using hex and gridless very difficult". Users therefore switch imported scenes to hex by hand, and the importer added a padding option rather than hex support.

Because no `grid.type` is given, Foundry uses its default. Per Foundry's docs, "All newly created scenes default to square grids". [Foundry – Scenes](https://foundryvtt.com/article/scenes/)

### 3. How positions map into Foundry, and why changing the grid type afterwards works

- The importer converts every wall, portal and light point as `(uvttCoord − map_origin) × pixelsPerGrid + sceneDimensions.sceneX/Y` (`makeWall` ≈L939–953, `GetDoors` ≈L1088–1108, `GetLights` ≈L1125–1135). Foundry stores the results as absolute pixel coordinates, independent of grid type. Scene width/height = `map_size × pixelsPerGrid`.
- So the UVTT "square" unit is just a scale factor between image pixels and file coordinates. Any `pixels_per_grid` value gives correctly placed walls, as long as `map_size = image_px / pixels_per_grid` is used consistently (`map_size` is a float in the spec).
- Light radius is the exception: `dim = light.range × game.system.grid.distance`, `bright = dim/2` (≈L1141–1142). Range is therefore measured in "grid units", so choose `pixels_per_grid` to equal the real cell size if light ranges should be meaningful.
- Foundry supports these grid types: `GRIDLESS 0, SQUARE 1, HEXODDR 2, HEXEVENR 3, HEXODDQ 4, HEXEVENQ 5`. [CONST.GRID_TYPES](https://foundryvtt.com/api/variables/CONST.GRID_TYPES.html) The GM picks one in Scene Config → Grid Type ("Hexagonal Columns/Rows, Odd/Even"; columns = flat-topped, rows = pointy-topped) and can align it with the Grid Configuration/Alignment tool. [Foundry – Scenes](https://foundryvtt.com/article/scenes/), [HexagonalGrid API](https://foundryvtt.com/api/classes/foundry.grid.HexagonalGrid.html)
- Foundry's `grid.size` for hex is "the size of a grid space in pixels"; the class exposes separate `sizeX`/`sizeY`. [HexagonalGrid API](https://foundryvtt.com/api/classes/foundry.grid.HexagonalGrid.html) *Unverified here:* which hex dimension `size` maps to (flat-to-flat vs. point-to-point). Whatever `pixels_per_grid` we export, the GM will probably need the grid tool to fine-tune size and offset.
- **Caveat (padding):** walls include the padding offset `sceneX/sceneY`, which Foundry computes per grid type (`BaseGrid.calculateDimensions(width, height, padding)` rounds padding to whole cells). Switching square → hex on a padded scene may change that offset. Foundry says it "will attempt to reposition … walls, lights … when the scene dimensions change", but also warns that grid-size and padding changes "may change the alignment of walls, lights". [Foundry – Scenes](https://foundryvtt.com/article/scenes/), [BaseGrid v12 API](https://foundryvtt.com/api/v12/classes/foundry.grid.BaseGrid.html) *Not tested here.* The safe advice is to import with padding 0, or to check alignment after switching to hex.

### 4. Dungeondraft and hex

- Vanilla Dungeondraft has a fixed square grid ("In Vanilla Dungeondraft, the grid is set to 256x256 pixels"). Hex grids come only from the **Custom Snap** mod (bundled since Dungeondraft 1.2.0.0), which offers Square, Horizontal Hex, Vertical Hex and Isometric snapping/grid display. [Dungeondraft Encyclopaedia – Custom Snap](https://dungeondraft-encyclopaedia.gitbook.io/guide/custom-assets-and-mods/some-useful-mods/custom-snap)
- A Dungeondraft UVTT export embeds the image plus standard UVTT data. [Dungeondraft Encyclopaedia – Universal VTT](https://dungeondraft-encyclopaedia.gitbook.io/guide/final-steps/exporting-your-map/universal-vtt) We found no first-party documentation of any hex field in `.dd2vtt`. Since the format (§1) and the main importer (§2) have nowhere to put one, a hex Dungeondraft map exports with a square `pixels_per_grid` (256 by default, or the export PPI) and the GM re-grids it in the VTT. *Not tested here* with a real hex `.dd2vtt`. A quick check while assembling the benchmark set (ticket 04) would confirm it.

## Implications for v1

1. The UVTT file cannot say "hex", so hex type and orientation detection has no output channel. Its only use would be in-tool UI hints.
2. Hex battlemats still import fine as long as walls, portals and lights are correct. The grid only affects token snapping and measurement, which the GM fixes in Foundry in seconds.
3. Recommendation: v1 detects **square grid + pixels-per-grid** only. For a hex (or unknown) battlemat, let the GM enter or confirm pixels-per-grid (or fall back to a nominal value), then show "set hex grid type in Foundry after import; import with padding 0". Revisit hex detection only if a consumer starts honouring a grid-type field.
4. The glossary's **Grid** definition ("square or hex cell layout, described by its type …") is broader than what a UVTT file can store. In the file, only pixels-per-grid survives.

## Sources

- Arkenforge, "All about Universal VTT files": https://arkenforge.com/universal-vtt-files/
- moo-man/FVTT-DD-Import @ 3c78eb1 (6.1.1): https://github.com/moo-man/FVTT-DD-Import/blob/3c78eb1b640f00b9bc9b3e30382ebbd03ee374ba/ddimport.js , https://github.com/moo-man/FVTT-DD-Import/blob/3c78eb1b640f00b9bc9b3e30382ebbd03ee374ba/importer.hbs , https://github.com/moo-man/FVTT-DD-Import/blob/3c78eb1b640f00b9bc9b3e30382ebbd03ee374ba/module.json
- FVTT-DD-Import issue #52: https://github.com/moo-man/FVTT-DD-Import/issues/52
- Foundry VTT, Scenes article: https://foundryvtt.com/article/scenes/
- Foundry API, CONST.GRID_TYPES: https://foundryvtt.com/api/variables/CONST.GRID_TYPES.html
- Foundry API, HexagonalGrid: https://foundryvtt.com/api/classes/foundry.grid.HexagonalGrid.html
- Foundry API v12, BaseGrid: https://foundryvtt.com/api/v12/classes/foundry.grid.BaseGrid.html
- Dungeondraft Encyclopaedia, Custom Snap: https://dungeondraft-encyclopaedia.gitbook.io/guide/custom-assets-and-mods/some-useful-mods/custom-snap
- Dungeondraft Encyclopaedia, Universal VTT: https://dungeondraft-encyclopaedia.gitbook.io/guide/final-steps/exporting-your-map/universal-vtt
- (secondary) arrowedisgaming/uvtt-exporter technical brief: https://github.com/arrowedisgaming/uvtt-exporter/blob/master/docs/technical-brief.md
