# Battlemat to UVTT

Labels: wayfinder:map

## Destination

A spec ready to hand off for implementation. It covers a local web tool that turns a battlemat into a draft of grid, walls, portals, and lights; lets the GM correct and sign off each feature category; and exports a UVTT file validated by importing it into Owlbear Rodeo's Smoke & Spectre! extension. The file stays format-compliant so Foundry's Universal Battlemap Importer should also work, but Foundry is not tested.

## Notes

- Domain: fantasy tabletop battlemats and the Universal VTT format. Use the vocabulary in [GLOSSARY.md](../../GLOSSARY.md).
- Every session: consult `domain-modeling` and keep GLOSSARY.md current.
- Goal is a useful draft, not perfect automation: aim for roughly 80–90% of the data so the GM only reviews and corrects it.
- Personal tool first; it may be open-sourced later. No multi-user use and no hosting.
- Input: a single raster battlemat (PNG/JPG/WebP).
- Grid: detect pixels-per-grid automatically; the GM confirms or overrides. Square grids only (see Out of scope).
- Portals: doors and windows.
- Lights: point lights at visible light sources. An optional global/ambient light setting (neither importer reads it). Export target (Smoke & Spectre by default, or Foundry) decides the range unit written.
- Review: a local web app with a canvas overlay. Sign-off is per feature category, and export is enabled once walls, portals, and lights are all signed off.
- Accuracy: compare detection approaches against the benchmark set ([benchmark/manifest.md](../../benchmark/manifest.md)); the spec carries no formal % metric.

## Decisions so far

<!-- one line per closed ticket: [title](link): gist -->

- [UVTT format: what walls, portals, and lights can express](issues/01-uvtt-format-capabilities.md): everything is measured in grid units and grids are square only. Doors and windows differ only by `closed`. Foundry ignores environment fields and light shadows; colours must be `ffRRGGBB`; embed PNG/WebP.
- [Hex grids in UVTT and the Foundry importer](issues/02-hex-grid-support.md): UVTT can't express hex and the importer always creates square-grid scenes, so for hex maps the GM switches the grid type in Foundry after import.
- [Detection approaches for battlemat features](issues/03-detection-approaches.md): the bake-off shortlist is classical computer vision for the grid and walls, and SAM 3 text prompts vs. a vision-LLM for portals and lights. No existing battlemat tool detects portals.
- [How Smoke & Spectre imports UVTT](issues/08-smoke-and-spectre-import.md): one export works in both importers via a checklist. Smoke never imports windows, reads light range as feet, uses intensity only for edge softness, and stretches the image to `map_size × pixels_per_grid`.
- [Assemble the benchmark set](issues/04-benchmark-set.md): five core maps (dungeon, painted interior, cave, outdoor, pixel art) in [benchmark/](../../benchmark/manifest.md), plus extra and generator groups. Three ship `.dd2vtt` keys and two Zeitgeist Foundry scenes need converting. Lights are scored only where keys have them, and Quickmap generator maps are scored separately.
- [Convert Foundry scenes into benchmark answer keys](issues/09-convert-foundry-answer-keys.md): both Zeitgeist scenes are now `answer-key.uvtt` files, scored on door-stamped `*-doors.webp` images. Lake Tower's ground floor has only 4 lights, not 9. Walls are unjoined 2-point segments, Foundry's placement can be about 0.12 grid off the painted wall, and light range/intensity are author choices, so score lights on position.
- [Review and sign-off UI behaviour](issues/06-review-ui-prototype.md): use guided category review with editable UVTT attributes, separate structural/object geometry layers, and export gated on sign-off.
- [Detection approach bake-off](issues/05-detection-bake-off.md): classical CV for everything (no ML, no GPU), useful on 5 of 7 benchmark maps. Walls are auto-picked between floor boundary and paired edges, and the GM can switch. Portals are door-sized wood bars plus wall gaps; lights are flame blobs. The GM always confirms the grid before detection.
- [Tech stack](issues/07-tech-stack.md): the tool is a uv-installed Python (OpenCV) backend on a localhost FastAPI server and a no-build vanilla JS canvas UI. The backend is stateless; the browser holds and autosaves the draft, and Python builds the UVTT export. It's tested on Windows and a Red Hat 9 VM with pytest, synthetic fixtures and Playwright for Python. The benchmark harness is a Windows-only dev command.
- [Wall clean-up rules](issues/11-wall-clean-up-rules.md): detector output is snapped, clipped, and joined into polylines. Groups up to 2 grid become object outlines; structural walls are then cut at portals. There's no curve handling, and GM-drawn walls are never touched.
- [Detection run and re-detect flow](issues/12-detection-run-flow.md): the GM must confirm the grid (overlay, runner-up sizes, free entry) before the other detectors run. A grid change resets the whole draft. A wall strategy switch ("Floor outline" / "Wall centrelines") replaces all walls and portals after a confirmation, and leaves lights alone.
- [Light defaults](issues/13-light-defaults.md): every light starts at 8 squares, intensity 1, `ffffb450`, shadows on. A per-draft export target (Smoke & Spectre by default, or Foundry) sets the range unit shown and written: Smoke gets squares × feet-per-square (default 5, as an integer), Foundry gets squares. Ambient stays as a collapsed optional setting that neither importer reads.
- [Undo and redo](issues/14-undo-redo.md): v1 has one in-memory history of up to 100 snapshots of the draft and sign-off state; it isn't autosaved. Every edit, sign-off, wall strategy switch, and grid change is one undoable step, and undo restores any sign-off an edit cleared. Undo jumps to the affected category. "Discard and start over" clears the history.
- [Export and validation workflow](issues/15-export-and-validation.md): one Python validator auto-fixes the cross-importer checklist and blocks only a wall-less file; size limits only warn. Smoke import is checked by a manual recorded checklist on the five core maps. A pre-download summary dialog shows counts, value-changing fixes, and target-specific after-import notes (windows → *Enable Window* in Smoke), with a target toggle. Download is `<stem>-<target>.uvtt`.

## Not yet specified

Nothing left: the route is clear. The decisions above are collected in [spec.md](spec.md). Next step: break it into tickets with `/to-tickets`.

## Out of scope

- Importing an existing UVTT file as input (not in v1).
- Secret doors: the GM adds them by hand.
- Detecting hex grids. UVTT and both importers can't express them ([Hex grids in UVTT and the Foundry importer](issues/02-hex-grid-support.md)), so the GM sets the hex type in the VTT after import.
- Curve fitting for curved walls (e.g. round towers): the GM redraws them in review ([Wall clean-up rules](issues/11-wall-clean-up-rules.md)).
- Checking input battlemat resolution/quality (a later addition, beyond this destination).
- Multi-user use, accounts, or hosting.
