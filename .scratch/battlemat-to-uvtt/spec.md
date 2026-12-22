# Spec: Battlemat to UVTT

Status: ready-for-agent

Source: [map.md](./map.md) and its resolved tickets in [issues/](./issues/). Vocabulary follows [GLOSSARY.md](../../GLOSSARY.md). Respects [ADR 0001: Python backend for detection](../../docs/adr/0001-python-backend-for-detection.md).

## Problem Statement

A GM who wants dynamic lighting and fog of war in a VTT (Owlbear Rodeo with the Smoke & Spectre! extension, or Foundry) needs every wall, door, window, and light drawn by hand on top of a battlemat. Most battlemats are plain raster images with no wall or lighting data. Tracing them is slow and tedious, often taking longer than the session prep it supports. Existing tools either need the map to come from a specific editor (Dungeondraft) or detect only walls, never portals or lights. The GM wants to start from a battlemat image and get a UVTT file that imports cleanly, without drawing every feature by hand.

## Solution

A local, single-user web tool. The GM opens a battlemat (PNG/JPG/WebP), confirms the detected grid, and gets a draft of walls, object outlines, portals (doors and windows), and lights produced by classical computer vision in seconds. The aim is to get roughly 80–90% of the features right so the GM only reviews and corrects. The GM walks a guided review (Walls, then Portals, then Lights) on a canvas overlay, edits geometry and every UVTT attribute, and signs off each feature category. Once all three are signed off, the GM picks an export target (Smoke & Spectre by default, or Foundry), reads a pre-download summary of counts, fixes, and after-import notes, and downloads a validated UVTT file. The file is format-compliant for both importers. It is checked against Smoke & Spectre; Foundry is not tested.

## User Stories

### Install and launch

1. As a GM, I want to install the tool with uv from a clone or with `uv tool install`, so that I don't have to manage a Python installation myself.
2. As a GM on Red Hat 9, I want the tool to run even though the system Python is 3.9, so that I can use my Linux VM.
3. As a GM on Windows, I want the tool to run natively without WSL, so that it works on my everyday machine.
4. As a GM, I want `enrich-uvtt` to start a local server and open my browser, so that I can start working at once.
5. As a GM, I want `enrich-uvtt <path>` to open a battlemat directly, so that I can skip the file picker.
6. As a GM, I want the server to listen only on localhost, so that my maps aren't exposed on the network.

### Opening a battlemat

7. As a GM, I want to open a battlemat with a file picker, so that I can choose a map from disk.
8. As a GM, I want to drag and drop a battlemat onto the page, so that opening a map is quick.
9. As a GM, I want PNG, JPG, and WebP battlemats to be accepted, so that I can use maps from any source.
10. As a GM, I want my last draft for a battlemat restored when I reopen it, so that a reload or crash doesn't lose my review work.
11. As a GM, I want a "discard and start over" action behind a confirmation, so that I can throw away a draft I don't want.

### Grid confirmation

12. As a GM, I want the detected grid drawn over the battlemat, so that I can see at a glance whether it lines up.
13. As a GM, I want to see the top grid size plus up to three runner-up sizes, so that I can pick the right one when the first guess is wrong.
14. As a GM, I want to click a runner-up size to preview it on the overlay, so that I can compare candidates visually.
15. As a GM, I want to type a pixels-per-grid value myself, so that I can fix a grid the detector got wrong (for example on a painted gridless map).
16. As a GM, I want a warning when my typed size doesn't tile the image exactly, so that I know importers will stretch the map slightly.
17. As a GM, I want the tool to require grid confirmation before it detects anything else, so that walls, portals, and lights are built on the right grid.
18. As a GM, I want no confidence score shown, so that I'm not misled by a number that doesn't flag the failure cases.
19. As a GM with a hex map, I want a reminder at the grid step to set the hex grid type in my VTT after import, so that I know what to do, since UVTT can only store square grids.
20. As a GM, I want to change the grid after review has started, after a confirmation, so that I can recover from a wrong grid choice.
21. As a GM, I want my wall strategy choice kept when I change the grid, so that I don't have to pick it again.

### Detection

22. As a GM, I want wall, portal, and light detection to run together in seconds with a spinner, so that I'm not waiting long or wondering whether it's working.
23. As a GM, I want detection to need no GPU and no ML model, so that it runs on any laptop or VM.
24. As a GM, I want the wall strategy picked automatically from the battlemat's border, so that I usually get the better result without thinking about it.
25. As a GM, I want detected walls snapped to the half-grid and joined into polylines with corners kept, so that walls are tidy and light doesn't leak at corners.
26. As a GM, I want small free-standing groups (at most 2 grid on their longest side) put on a separate object outline layer, so that furniture and pillars don't clutter the structural walls.
27. As a GM, I want short stubs attached to structural walls kept as walls, so that real wall details aren't moved to the object layer.
28. As a GM, I want nothing silently dropped except zero-length segments, so that I decide what to delete.
29. As a GM, I want walls clipped to the map rectangle, so that Foundry doesn't drop them.
30. As a GM, I want structural walls cut where each detected portal sits, with the portal's endpoints snapped to the cut ends, so that an open door actually opens in both importers.
31. As a GM, I want door-sized wood bars and roughly one-cell gaps in walls detected as portals, so that most doors are already in place.
32. As a GM, I want small bright warm blobs (flames) detected as lights, so that torches and braziers are already in place.
33. As a GM, I want every detected light to start at 8 squares, intensity 1, colour `ffffb450`, and shadows on, so that lights behave like a standard torch.

### Guided review: general

34. As a GM, I want a guided three-step review (Walls, then Portals, then Lights), so that I review one feature category at a time.
35. As a GM, I want to jump between the review steps, so that I can go back and fix something.
36. As a GM, I want to pan and zoom the canvas, so that I can check fine details on large maps.
37. As a GM, I want each category drawn as an overlay on the battlemat, so that I can compare the draft with the art.
38. As a GM, I want to select a feature and edit its UVTT attributes in a side panel, so that I have exact control over the exported values.
39. As a GM, I want an attribute change to apply when I press Enter or leave the field, so that half-typed values don't count as edits.

### Walls

40. As a GM, I want to add a wall by drawing it on the canvas, so that I can fill in missed walls.
41. As a GM, I want to move wall points by dragging them, so that I can line walls up with the art.
42. As a GM, I want to split a wall, so that I can make an opening or reshape part of it.
43. As a GM, I want to delete walls, so that I can remove stray walls from furniture edges.
44. As a GM, I want to edit a wall's coordinates in grid units, so that I can place it exactly.
45. As a GM, I want structural walls and object outlines shown as separate layers, so that I can review them separately.
46. As a GM, I want to move an object outline to the structural layer, or drop it, so that I decide which objects block sight.
47. As a GM, I want an opt-in checkbox to export object outlines as structural walls, so that importers that ignore the object layer still block on them.
48. As a GM, I want to switch wall strategy between "Floor outline" ("Best when the map sits on a plain background") and "Wall centrelines" ("Best for thick drawn walls") on the Walls step, with the auto-picked one marked, so that I can try the other strategy when the first one is poor.
49. As a GM, I want a strategy switch to replace all walls, object outlines, and portals and to leave lights alone, so that I don't get duplicate or overlapping walls.
50. As a GM, I want a confirmation that lists the wall and portal edits I'll lose before a strategy switch, so that I don't lose work by accident.
51. As a GM, I want my drawn and edited walls never rewritten by clean-up, so that my corrections stay as I made them.
52. As a GM with curved walls, I want to redraw them by hand, so that I can fix the staircased walls the half-grid snap produces.

### Portals

53. As a GM, I want to add, move, and delete portals, so that I can fix missed or wrong doors and windows.
54. As a GM, I want to toggle a portal between door and window, so that I can mark windows, which the detector can't tell apart from doors.
55. As a GM, I want to edit a portal's position, both bounds endpoints, rotation, closed state, and freestanding flag, so that every UVTT portal attribute is under my control.
56. As a GM, I want the wall gap to stay when I delete a portal, so that I can close it myself if I want.
57. As a GM, I want to add secret doors by hand, so that I can include them even though they're never detected.

### Lights

58. As a GM, I want to place a light by clicking, with the same defaults as a detected flame, so that hand-placed and detected lights match.
59. As a GM, I want to move and delete lights, so that I can fix misses (unlit torches) and extras (yellow decorations).
60. As a GM, I want to edit a light's position, range, intensity, colour, and shadows, so that every UVTT light attribute is under my control.
61. As a GM, I want light range shown in feet for Smoke & Spectre and in squares for Foundry, so that I edit it in the unit my importer uses.
62. As a GM, I want to set feet per square (default 5), so that ranges for Smoke & Spectre match my game system.
63. As a GM, I want an optional ambient light setting, collapsed in the Lights step and noted as not read by either importer, so that I can keep a compliant `environment` without being misled.

### Sign-off

64. As a GM, I want to sign off each feature category explicitly, so that I have confirmed each one before export.
65. As a GM, I want any edit in a signed-off category to clear its sign-off, so that export never runs on unreviewed changes.
66. As a GM, I want to undo a sign-off, so that I can reopen a category.
67. As a GM, I want export disabled until walls, portals, and lights are all signed off, so that I can't export a half-reviewed draft.
68. As a GM, I want my sign-offs autosaved along with the draft, so that a reload doesn't reset my progress.

### Undo and redo

69. As a GM, I want Ctrl+Z / Ctrl+Shift+Z and toolbar buttons for undo and redo, so that I can back out mistakes quickly.
70. As a GM, I want every edit, toggle, setting change, sign-off, strategy switch, and grid change to be one undoable step, so that undo is predictable.
71. As a GM, I want undoing a strategy switch or grid change to restore the previous state without re-running detection, so that undo is instant and exact.
72. As a GM, I want undoing an edit to restore the sign-off that the edit cleared, so that I don't have to sign off again.
73. As a GM, I want undo and redo to jump to the affected review step and briefly highlight the feature, so that I can see what changed.
74. As a GM, I want undo/redo tooltips that name the step (for example "Undo: move wall"), so that I know what will happen.
75. As a GM, I want up to 100 steps of history, so that I can undo a long run of edits.
76. As a GM, I want a new edit to clear the redo stack, so that history stays linear.
77. As a GM, I accept that history is empty after a reload and is cleared by "discard and start over", so that local storage stays within its quota.

### Export

78. As a GM, I want to choose the export target per draft (Smoke & Spectre by default, or Foundry), so that the file fits the importer I use.
79. As a GM, I want switching target to convert every light range with no loss and keep the Lights sign-off, so that switching is safe.
80. As a GM, I want a summary dialog before the download, so that I know what I'm exporting.
81. As a GM, I want the dialog to show counts of walls, object outlines, doors, windows, and lights, so that I can sanity-check the result.
82. As a GM, I want the dialog to warn when the file exceeds 25 MB, 67 MP, or 11,000 px per edge, without blocking, so that I know the importer may reject or downscale it.
83. As a GM, I want the dialog to list only the auto-fixes that change geometry or values, with counts (for example features clipped to the map edge, ranges rounded to whole feet), so that I see the changes that matter without noise.
84. As a GM exporting for Smoke & Spectre, I want a note that "N windows will import as open doors; use *Enable Window*", so that I know the fix to make after import.
85. As a GM, I want a note that ambient light isn't read by either importer, so that I'm not surprised.
86. As a GM exporting for Foundry, I want a note that "Foundry import is untested", so that I know the level of confidence.
87. As a GM, I want a target toggle inside the dialog that updates the notes and file name, so that I can change my mind at the last step.
88. As a GM, I want export blocked only when there are no walls at all, with a clear reason, so that I never download a file Smoke & Spectre would reject.
89. As a GM, I want the file downloaded by the browser as `<battlemat stem>-<target>.uvtt` (for example `crypt-smoke.uvtt`), so that exports for each target are easy to tell apart.
90. As a GM, I want the server to write no files, so that my disk only gets the file I download.
91. As a GM, I want my draft, sign-offs, and undo history kept after export, so that I can keep editing and export again.
92. As a GM, I want PNG and WebP battlemats embedded byte-for-byte and JPEG re-encoded to WebP, so that image quality is kept and Foundry doesn't mislabel the image.
93. As a GM importing into Smoke & Spectre, I want the image and grid to line up exactly, so that walls sit on the painted walls.
94. As a GM importing into Foundry, I want a format-compliant file, so that Foundry's Universal Battlemap Importer should work even though it isn't tested.

### Developer

95. As a developer, I want one Python export validator that runs on every export and that tests reuse, so that the cross-importer checklist lives in one place.
96. As a developer, I want pytest tests on small synthetic battlemats generated in the tests, so that the suite needs no benchmark art and can be committed.
97. As a developer, I want a few Playwright end-to-end flows, so that open, review, sign-off, and export are covered in a real browser.
98. As a developer, I want both suites to run on Windows and on the Red Hat 9 VM, so that both supported platforms are checked.
99. As a developer, I want a benchmark harness dev command that scores drafts against the benchmark answer keys, so that I catch detection regressions.
100. As a developer, I want a recorded, dated manual Smoke & Spectre import checklist for the five core benchmark maps, so that importer compatibility is checked when export code changes and before a release.
101. As a developer, I want one documented local check command per platform (ruff, pyright, tests), so that quality checks are easy to run.

## Implementation Decisions

### Architecture

- **Python backend with a vanilla JS canvas UI** over a local HTTP API (ADR 0001). The backend uses FastAPI + uvicorn bound only to `127.0.0.1`, and detection uses `opencv-python-headless`, numpy, shapely, scikit-image, and Pillow.
- **UI:** no-build vanilla JS (ES modules, JSDoc types with `// @ts-check`) on an HTML canvas, served as static files by the same server. No Node and no framework. It grows out of the guided sign-off variant (variant C) of the review UI prototype on the `prototype/review-signoff-ui` branch.
- **Packaging:** a uv-managed project with `requires-python >= 3.12` and a console entry point `enrich-uvtt [path]`. It starts the server and opens the browser, optionally with a battlemat already loaded.
- **The backend is stateless.** The browser owns the draft, the sign-off state, and the undo history. The draft and sign-offs are autosaved to local storage, keyed by battlemat; the undo history is not.

### API contract (three calls)

- **`detect`**: takes the battlemat image and a confirmed pixels-per-grid, plus an optional wall strategy. Returns a full draft: structural walls, object outlines, portals, lights (with defaults), the auto-picked wall strategy, and the strategy used. Grid detection is a separate step that runs before confirmation. It can be a mode of the same call or a fourth small call, whichever is simpler, but the grid must be confirmed before the other detectors run. It returns the top size plus up to 3 runner-up sizes and no confidence score.
- **Wall re-detect**: takes the battlemat, the confirmed grid, and the chosen wall strategy. Returns new walls, object outlines, and portals (portal detection and cut-at-portals re-run). Lights are not part of the response.
- **`export`**: takes the battlemat, the reviewed draft, and the per-draft settings (export target, feet per square, ambient, objects-as-walls opt-in). Returns either the validated UVTT file plus a summary report (counts, warnings, value-changing fixes, after-import notes), or a blocking error when there are no walls.

### Draft model (browser-held, sent to `export`)

- Grid: pixels-per-grid, with the battlemat's pixel size.
- Structural walls and object outlines: lists of polylines in grid units, each tagged detector-made or GM-made/edited, so that clean-up never touches GM work.
- Portals: position, two `bounds` endpoints, rotation (radians), `closed` (true = door, false = window), and `freestanding`.
- Lights: position, range **always stored in grid squares**, intensity, colour `ffRRGGBB`, and shadows.
- Per-draft settings: export target (Smoke & Spectre default / Foundry), feet per square (default 5), ambient (`baked_lighting: true`, `ambient_light: "ffffffff"` by default), objects-as-walls opt-in (off by default), and wall strategy.
- Sign-off state: one flag per feature category.

### Grid detection

- Score every square size that tiles the image exactly by the periodicity of its edge projections. Pick the smallest near-best size of at least 50 px. Return up to 3 runners-up.
- There is no grid offset: the origin is always 0,0.
- A GM-typed size that doesn't tile the image is accepted with a warning.

### Wall detection and clean-up

- **Strategies:** floor boundary ("Floor outline"), which outlines the walkable floor and is picked when the border is a uniform void; and paired edges ("Wall centrelines"), the centreline between two parallel edges 0.1–0.5 grid apart, picked otherwise.
- **Clean-up order** (detector output only, on first detection and on every strategy-switch re-detect):
  1. centrelines, collinear and near-parallel merge, half-grid snap;
  2. drop zero-length segments and clip to the map rectangle;
  3. join segments that share an endpoint into polylines, splitting where three or more meet;
  4. classify each connected group: a bounding box of at most 2 grid on the longest side makes an object outline; otherwise it's structural. Stubs attached to structural walls stay structural;
  5. cut structural walls at each portal and snap the portal's bounds endpoints to the cut ends.
- No curve fitting.

### Portal and light detection

- **Portals:** brown, door-sized bars whose two ends both touch a wall, plus gaps of about 1 cell between collinear walls. Every detected portal starts as a door (`closed: true`).
- **Lights:** small bright warm blobs. Every light, whether detected or hand-placed, starts at range 8 squares, intensity 1, colour `ffffb450`, and shadows `true`. Blob size and colour don't change the defaults.

### Detection run and re-detect flow

- The flow is: load → grid detection → mandatory grid confirmation → walls, portals, and lights together (spinner) → guided review on Walls.
- **Grid change after review starts:** after a confirmation, it discards the whole draft and all sign-offs, then re-runs detection. The wall strategy choice is kept.
- **Strategy switch:** the only re-detect trigger, available only on the Walls step. It replaces all walls, object outlines, and portals, including GM-made ones. It clears the Walls and Portals sign-offs and leaves lights untouched. The confirmation lists the lost GM edits when there are any.

### Review UI behaviour

- Guided steps Walls → Portals → Lights, with free navigation between them.
- Canvas overlay with direct manipulation plus an attribute panel showing every UVTT field. Coordinates are edited in grid units, and light range in the target's unit (feet for Smoke, squares for Foundry), converted to and from squares in the draft.
- Structural walls and object outlines are separate layers under the one Walls sign-off. Object outlines can be promoted or deleted, and the opt-in checkbox exports them as structural walls.
- Sign-off is per feature category. An edit in a category clears its sign-off. Export is enabled only when all three are signed off.
- Ambient is a collapsed optional setting on the Lights step.

### Undo and redo

- One linear in-memory history of up to 100 snapshots of (draft + sign-off state), oldest dropped first.
- One step is: a geometry drag/add/split/delete, an attribute commit (Enter or blur), a door/window toggle, a per-draft setting change, a sign-off or un-sign-off, a strategy switch, or a grid change. A new step clears the redo stack.
- Undo and redo restore snapshots; they never re-run detection. Undoing an edit restores any sign-off the edit cleared.
- Undo and redo switch to the affected step and briefly highlight the affected feature. Tooltips name the step.
- History is not autosaved. "Discard and start over" clears it and can't be undone.

### Export validator and file

- A single Python checklist function runs on every export and is reused by tests. It auto-fixes and writes:
  - `format` 0.3, `map_origin` 0,0, integer `pixels_per_grid`, `map_size` = image px / ppg (may be a float);
  - every array present, including `objects_line_of_sight: []` (all object outlines go to `line_of_sight` when the opt-in is on);
  - `ffRRGGBB` colours and 2-point portal bounds;
  - features clipped to the map rectangle;
  - light range in the target's unit: Smoke = squares × feet per square, rounded to an integer; Foundry = squares;
  - `environment` from the ambient setting.
- It **blocks** only when both `line_of_sight` and `objects_line_of_sight` would be empty.
- **Image:** PNG and WebP are embedded byte-for-byte, and JPEG is re-encoded to WebP q90. Over 25 MB, 67 MP, or 11,000 px per edge gives a warning, never a block.
- **Summary report:** counts (walls, object outlines, doors, windows, lights), warnings, value-changing fixes with counts (format-level fixes are silent), and target notes (Smoke: windows import as open doors, use *Enable Window*; both: ambient not read; Foundry: untested). Notes are never written into the file.
- **Export target** changes only the light range unit and the notes.

### Download

- The browser downloads the `export` response with a Blob and `<a download>`, named `<battlemat stem>-<target>.uvtt` with target `smoke` or `foundry`. The server writes no files.
- After export nothing resets.

### Benchmark harness

- A permanent, Windows-only dev command that runs the detectors on the benchmark set and scores them against each `answer-key.uvtt`: wall F1 at 0.3 grid tolerance (at least 0.12 grid for the Zeitgeist maps), and portal and light matching on position.
- It uses the door-stamped `*-doors.webp` images for the two Zeitgeist maps, scores lights only where keys have them, and reports the generator group separately. Benchmark art is git-ignored and stays local.

## Testing Decisions

- **What makes a good test:** it checks external behaviour at a seam, not implementation details. Assert on what the API returns or what the GM sees and downloads, not on internal helpers, intermediate masks, or private data structures. Don't use golden whole-file snapshots: assert each checklist item and behaviour on its own.
- **Seam 1: the local HTTP API** (pytest + FastAPI TestClient). This is the main seam for everything in Python. Inputs are small synthetic battlemats and synthetic drafts generated inside the tests, never benchmark art. Cover:
  - grid detection: an exactly tiling synthetic grid returns the right size and runners-up; gridded and gridless synthetic maps;
  - wall strategies: a void-bordered map picks floor boundary, other borders pick paired edges, and forcing a strategy is honoured;
  - clean-up: half-grid snap, joined polylines at corners, splits at junctions of three or more, small groups classified as object outlines, attached stubs kept structural, zero-length segments dropped, clipping, cuts at portals with snapped bounds;
  - portal and light detection on synthetic doors and flames, and light defaults;
  - wall re-detect returns walls, object outlines, and portals, but no lights;
  - export: every validator auto-fix; range 40 (Smoke, 5 ft) and 8 (Foundry) for the default flame; integer rounding for Smoke; feet-per-square changes; byte-for-byte PNG/WebP and JPEG → WebP; size-limit warnings; the no-walls block; the objects-as-walls opt-in; summary counts, value-changing fix reports, and target notes.
- **Seam 2: the browser UI** (Playwright for Python against the real local server). A few end-to-end flows:
  - open a synthetic battlemat → confirm grid (including choosing a runner-up and typing a size) → review → sign off all three → export → check the downloaded file name and that it parses as UVTT;
  - export gating: disabled until all three sign-offs, and an edit clears that category's sign-off;
  - undo/redo: an edit, a sign-off restored by undo, undo jumping to another step, undo of a strategy switch;
  - autosave: a reload restores the draft and sign-offs with empty history; "discard and start over";
  - export target toggle in the dialog updates the range display, notes, and file name, and keeps the Lights sign-off.
- **Not test seams:** the benchmark harness is a dev regression command (Windows only). Smoke & Spectre compatibility is checked by the manual recorded checklist on the five core benchmark maps (Scene import path: image/grid alignment, walls blocking, doors, windows arriving as open doors, the 40 ft light radius), with a dated results line per run. Foundry is covered only by pytest and format compliance.
- **Prior art:** there is no production code or test suite yet. The closest prior art is on the `prototype/detection-bake-off` branch: its classical detectors and scoring harness are the starting point for the detectors and the benchmark harness. The review UI prototype on `prototype/review-signoff-ui` is the reference for UI behaviour.
- **Platforms:** both suites run on Windows and the Red Hat 9 VM. Quality checks are ruff (lint + format) and pyright for Python, editor-only type checking for JS, and one documented check command per platform. There's no CI until the repo has a remote.

## Out of Scope

- Importing an existing UVTT file as input.
- Detecting secret doors (the GM adds them by hand).
- Detecting or exporting hex grids (UVTT and both importers can't express them; the GM sets hex in the VTT after import).
- Curve fitting for curved walls.
- Checking input battlemat resolution or quality.
- ML or GPU-based detection (SAM 3, vision LLMs).
- Telling doors from windows automatically.
- Persisting undo history across reloads.
- Automated Smoke & Spectre or Foundry import testing, and any Foundry testing beyond format compliance.
- Multi-user use, accounts, hosting, and CI (until the repo has a remote).
- macOS support (it should work, but is untested).

## Further Notes

- Expect the draft to be useful on most maps but not all: the bake-off found it useful on 5 of 7 benchmark maps. It failed on Lake Tower (painted, curved walls) and Bone Crypt (artefacts). Painted maps produce stray walls from furniture edges. The review flow, not detection accuracy, is what makes the output reliable.
- Smoke & Spectre facts the export relies on: it rejects a file with no walls, never imports windows (they arrive as open doors), reads range as feet and truncates it, uses intensity only for edge softness, ignores colour, shadows, and `environment`, and resamples the image to `map_size × pixels_per_grid`.
- Foundry facts: it reads range as grid units, ignores `objects_line_of_sight`, shadows, and `environment`, drops features outside the map rectangle, and mislabels Exif JPEG images.
- Setup the implementer needs (not a product decision): SSH key login and a host alias for the Red Hat 9 VM, and a bare repo over SSH or a `git bundle` to move code to it.
- Keep GLOSSARY.md current: use the terms "battlemat", "draft", "feature category", "object outline", "wall strategy", "export target", and "sign-off" in code and UI copy where they apply.
