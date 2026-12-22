# enrich-uvtt

Turns a fantasy battlemat image into a UVTT map file. Walls, portals, and lights are detected automatically, then the GM corrects and signs them off.

## Language

### Inputs and outputs

**Battlemat**:
A single raster image of a fantasy map (PNG/JPG/WebP) drawn for tabletop play, with no wall or lighting data.
_Avoid_: Map image, tile, scene

**UVTT file**:
A Universal VTT map file (`.dd2vtt` / `.uvtt`) that holds the battlemat image together with its grid, walls, portals, and lights.
_Avoid_: Export, scene file

**Export target**:
The VTT importer a UVTT file is written for: Smoke & Spectre (the default) or Foundry. They read a light's range in different units (feet vs. grid squares), so the choice decides what is written.
_Avoid_: Platform, VTT mode

**Grid**:
The battlemat's cell layout, described by its pixels-per-grid size. A UVTT file stores only square grids; a hex layout exists only in the VTT after import.
_Avoid_: Scale, cell size

**Grid lattice**:
The network of horizontal and vertical segments along the lines of a **Grid** and halfway between them. Each segment spans one square or half a square and is a possible stretch of **Wall**.
_Avoid_: Grid graph, wall lattice

### Map features

**Wall**:
A connected chain of points that blocks movement and line of sight.
_Avoid_: Line of sight, barrier, wall chain

**Point**:
A corner of a wall or object outline, or an end of a portal.
_Avoid_: Vertex

**Object outline**:
A line around a free-standing object (furniture, pillar, rubble) that the GM may export as a wall or drop. It is not part of the room structure.
_Avoid_: Object wall, prop

**Portal**:
A door or window: an opening in a wall that can be opened or closed. A portal whose two ends lie on the same wall, with the wall running straight between them, cuts that wall between them; any other portal (across a corner, or across a wall's open ends) is freestanding.
_Avoid_: Opening, gate

**Light**:
A point light source placed at a visible source in the battlemat, such as a torch, brazier, or fireplace.
_Avoid_: Lamp, illumination

**Feature category**:
One of the three kinds of map feature: walls, portals, or lights.

**Wall strategy**:
The way walls are found in a battlemat. **Floor boundary** (shown to the GM as "Floor outline") traces the edge of the walkable floor, keeping the wall just inside the drawn wall so it never lies on the floor. **Paired edges** ("Wall centrelines") follows the middle of thick drawn walls. One is picked automatically, and the GM can switch.
_Avoid_: Wall mode, wall detector

### Workflow

**GM**:
The person who reviews the draft and owns the final UVTT file.
_Avoid_: HM, user, DM

**Draft**:
The working set of grid, walls, object outlines, portals, lights, sign-offs, and export settings for one battlemat, from automatic detection through GM edits until a UVTT file is written.
_Avoid_: Prediction, suggestion

**Sign-off**:
The GM's explicit approval of one feature category after review. Export becomes available once every category is signed off.
_Avoid_: Approval, accept

**Answer key**:
The correct grid, walls, portals, and lights for one benchmark battlemat, against which a draft is scored.
_Avoid_: Ground truth, labels

**Benchmark set**:
A few sample battlemats, each with an answer key, used to compare detection approaches.
_Avoid_: Test data, golden set
