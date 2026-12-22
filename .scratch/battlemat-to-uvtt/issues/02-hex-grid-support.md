# Hex grids in UVTT and the Foundry importer

Type: research
Status: resolved

## Question

Can a UVTT file describe a hex grid, and does Foundry's Universal Battlemap Importer create a hex-grid scene from one? If not, what is the closest supported option (for example, setting the scene's grid type after import), and what does that mean for hex detection being worth doing in v1?

## Answer

No on both counts. UVTT has no grid-type field: positions are in "squares" and `pixels_per_grid` means pixels per square. The Universal Battlemap Importer (6.1.1) sets only `grid.size` and never `grid.type`, so every imported scene starts as Foundry's default square grid.

Closest option: export the hex battlemat as normal UVTT, with `pixels_per_grid` set to the hex cell size. After import, the GM switches Scene Config → Grid Type to the matching hex type (Foundry has 4) and aligns it with the grid tool. Walls, portals and lights are absolute pixel positions, so they stay aligned. Import with padding 0 (or check alignment), because padding offsets are computed per grid type.

v1 implication: hex detection has no output channel in the UVTT file, and the GM sets hex by hand anyway. Defer it. Detect square grid + pixels-per-grid only. For hex maps, let the GM confirm pixels-per-grid and show a "set hex type in Foundry" hint.

[findings](../research/hex-grid-support.md)
