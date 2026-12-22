# enrich-uvtt

Turns a fantasy battlemat image into a UVTT map file. See `GLOSSARY.md` and `docs/adr`.

## Windows 11 x64

After the first public release, use [Latest release](https://github.com/imbattable/map-to-uvtt/releases/latest).
Download **enrich-uvtt-windows-x64.zip**, not the source code. Select **Extract All**.
Open the extracted folder and double-click **enrich-uvtt.exe**. Keep the files together.
You do not need Python, a terminal or administrator rights. If Windows blocks the
unsigned pilot, report the warning. Do not disable security checks.

The editor opens in your browser. Your battlemat stays on your computer.
To quit, export your changes and close all editor tabs. The server stops after
15 seconds. If the browser does not connect within 60 seconds, start the app again.

To update, select **Updates** beside the version. Download the ZIP and extract
it to a new folder. Quit the old version and wait 15 seconds. Start the new
version and check its version number. Keep the old folder until you verify
the update. To go back, quit and start the old copy. Keep maps outside both folders.

## Run from source

```
uv tool install .          # or: uv run enrich-uvtt
enrich-uvtt [path]         # optional battlemat (PNG/JPG/WebP); server binds 127.0.0.1 only
```

For command-line use in the Windows ZIP, run `enrich-uvtt-cli.exe`.
Use `--no-browser` to print the address instead. Open it within 60 seconds.
Start the same version again to open a separate editor tab. An optional
battlemat opens only in that tab. Use `--port` if another app uses port 8765.
When two tabs edit a battlemat with the same name and dimensions, only the
first tab updates the persistent draft. Export changes in the other tab
before closing it. Its separate draft survives reloads but not tab closure.

Confirm the grid to open the draft. To change it later, open **Grid and scale** in
the side panel. Confirming a new size replaces the draft, edits and sign-offs,
but keeps the wall strategy. **Undo** restores the previous grid and draft together.

Detection marks only closed loops up to two grid squares across as object
outlines. Open pieces stay structural. Floor boundary reveals 0.1 grid past
the floor edge. On noisy rectangular rooms with a uniform background, it
fits straight faces and square corners without snapping the room to the grid.
It checks the fitted perimeter against the floor and keeps the original
contour if a wall would cross the floor. A visible passage edge on both sides
of a wooden door sets the jamb position. Where opposing shadows pinch a
passage, two continuous edges around a solid strip identify a crosswall.
On discrete-palette pixel-art battlemats whose repeated
two-colour floor pattern stands apart from the border background, it traces
grid-aligned exposed floor edges with that 0.1-grid reveal, reveals full
painted upright north wall faces at their far edge where present, and keeps
wood doors while ignoring open passages. Paired edges keeps wall centrelines,
also recovers well-supported concentric curved wall bands, traces straight wall
bands anchored to them, and infers portals from their gaps while rejecting
stairs and isolated scenery. A detected portal cuts the nearest straight
structural wall that spans both ends, or stays freestanding.

To draw an object outline, use **Draw wall**, then **Select** the line (not a
point) and choose **Object outline** in its popup. Choose **Structural** to
switch it back. Only structural walls host portals.

Drag a portal end at a doorway to move the adjoining wall ends with it. A
portal in the middle of a wall slides along it instead. Hold **Alt** to move
the portal end alone. **Undo** restores the portal and affected walls together.

## Develop

### Windows release

Build and test from the repository root on Windows x64 (PowerShell):

```powershell
uv run --locked playwright install chromium
$env:UV_PROJECT_ENVIRONMENT = 'build\.venv'
uv run --locked --no-dev --group package scripts\package_windows.py
Remove-Item Env:UV_PROJECT_ENVIRONMENT
$env:ENRICH_UVTT_ZIP = 'dist\enrich-uvtt-windows-x64.zip'
uv run --locked pytest tests\test_e2e.py -k portable_zip
Remove-Item Env:ENRICH_UVTT_ZIP
```

Update the package version and `uv.lock` for each release. Push a matching
`vX.Y.Z` tag. The Windows workflow builds and tests the ZIP and creates a
**draft** GitHub release. Before publication:

- Confirm distribution rights for the app, Python, bundled libraries and native
  binaries. Review `notices` in the ZIP and add any missing required notices.
- Test the downloaded ZIP on clean Windows 11 x64 as a standard user without
  Python. Double-click, open a battlemat, export, quit, update and roll back.
- Limit unsigned builds to the pilot. Resolve launch blocks before wider use.
- Check that the repository and published release are public. Verify the latest
  download while signed out immediately after publication.

### Checks

One-time browser install for the end-to-end tests: `uv run playwright install chromium`
(on Red Hat 9 also `uv run playwright install-deps chromium`, which needs root).

Check command (ruff lint + format, pyright, Deno type check of the `// @ts-check` UI JS,
glossary terms, pytest incl. Playwright). `uv sync` installs Deno too; no Node needed.

- Windows: `scripts\check.cmd`
- Red Hat 9: `bash scripts/check.sh`

Fast detection-only check (focused pytest suites for detection, grid, lights, portals,
wall cleanup, and benchmark scoring — skips Playwright and lint/type checks):

- Any platform: `uv run python scripts/check.py --detect`
- Or via the check scripts: `scripts\check.cmd --detect` / `bash scripts/check.sh --detect`

Run the full check before every commit and merge commit by enabling the hooks once per clone:
`git config core.hooksPath .githooks`

The glossary check (`scripts/check_glossary.py`) fails on any term `GLOSSARY.md` marks
`_Avoid_`, except the few with a second meaning listed in its `DUAL_MEANING`.


## Benchmark scoring (Windows only)

**Build your own benchmark.** A fresh clone includes the runner, probes and
[case manifest](benchmark/manifest.md), but no battlemats or answer keys.
In a coding agent that supports repository skills, run these in order:

1. [`/benchmark-scout`](.github/skills/benchmark-scout/SKILL.md) finds and ranks maps with independent answer keys.
2. [`/benchmark-ingest`](.github/skills/benchmark-ingest/SKILL.md) checks usage rights and validates each image against its key.
3. [`/benchmark-evaluate`](.github/skills/benchmark-evaluate/SKILL.md) scores the validated pairs and reviews overlays without changing the registered cases.

Keep assets and renders under `benchmark/`. Git ignores everything there except
the manifest, plus each skill's local reports under `.scratch/`.

Runs the editor's draft detection with both wall strategies on the local, git-ignored
`benchmark/` maps (see `benchmark/manifest.md`). Zeitgeist maps use their `*-doors.webp`
images. Core, extra and generator maps are reported separately. Missing maps are marked as
skipped.

```
powershell -ExecutionPolicy Bypass -File scripts\benchmark.ps1 [--benchmark <folder>] [--case <selector>]... [--probes <file>] [--render <dir>] [--fog] [--compare <ref-dir>] [--exceptions <file>] [--json]
```

In a git worktree, pass `--benchmark` or set `ENRICH_UVTT_BENCHMARK` to the main
checkout's `benchmark` folder. Use `--json` for machine-readable output (stdout stays
pure JSON with no extra logs). For the full local validation workflow, troubleshooting
missing art, and recorded five-core-battlemat findings, see
`docs/benchmark-validation.md`.

- **Case selection (`--case`):** repeatable; accepts a full case ID (e.g. `05-bone-crypt`,
  `x-guard-room`) or a unique numeric prefix (e.g. `05`). Unknown or ambiguous selectors
  exit with code 2. Focused runs are marked explicitly as not a full-suite pass.
- **Saving a reference (`--render <dir>`):** captures each draft once for scoring, storage
  and rendering. Writes a versioned `report.json` (revision, scope, case IDs, input and
  answer-key SHA-256 fingerprints, confirmed grid, tolerances, probe version, auto choice
  and full-precision scores for both strategies) and one folder per case with
  `geometry.json`, `input.png`, `key.png`, `floor-boundary.png` and `paired-edges.png`.
  All overlays share the battlemat's pixel extent, confirmed grid scale (computed from
  source width and answer-key map size) and legend.
- **Safe reference creation:** `--render` must target a new subdirectory inside the
  git-ignored `benchmark/` area (or the `--benchmark` folder, including from a worktree)
  and refuses to overwrite an existing non-empty directory (exit code 2).
- **Comparing against a reference (`--compare <ref-dir>`):** matches selected cases by ID
  against a saved reference `report.json` without rerunning the old detector. Compares
  `floor-boundary`, `paired-edges` and `auto` (current Auto vs reference Auto, even when
  Auto switches strategies) independently. Validates report version, input and answer-key
  fingerprints, confirmed grid, tolerances, probe version and case completeness (missing
  selected cases fail rather than skipping); differing code revisions alone are valid and
  both revisions are shown. Reports old value, new value, signed delta and verdict per
  unrounded metric (structural and combined wall precision/recall/F1, matched/missed/extra
  portals, near-miss ends and max dent) alongside strategy switches, grid choices, object
  outlines and lights in text and `--json`. Gains elsewhere cannot cancel a regression.
  Supports simultaneous `--render <candidate-dir>` without modifying or promoting the
  reference. Focused comparisons are distinguished from full-suite passes.
- **Reviewed exceptions (`--exceptions <file>`):** requires `--compare`. Accepts a
  versioned JSON file (`{"version": 1, "exceptions": [...]}`) where each entry explicitly
  specifies `reference` (must match the reference `report.json`'s `revision`),
  `reference_fingerprint` (64-char lowercase hex SHA-256 of the canonical reference
  `report.json` content, shown in comparison output, binding the exception to that
  immutable report even for `+dirty` revisions), `case`
  (must be in the compared cases), `strategy` (`floor-boundary`, `paired-edges`, or
  `auto`), `metric` (one exact comparable metric such as `structural_walls.recall`),
  `bound` (minimum permitted unrounded value for higher-is-better metrics, maximum for
  lower-is-better metrics), and a non-empty `reason`. Malformed, duplicate, or mismatched
  exceptions exit with code 2. Accepted tradeoffs appear with verdict `accepted` and their
  actual values, deltas, bounds, and reasons separately from unchanged results and
  regressions in text and `--json`. A wall-score exception only covers its exact metric
  and strategy and cannot suppress a portal regression, sight leak, exceeded bound, or any
  other failure. Never edit an answer key, overwrite a reference, or reuse an exception
  from an earlier reference.
- **Comparison exit codes:** `0` for a complete passing comparison (including reviewed
  exceptions within bound), `1` for any unaccepted regression, newly failed probe, or
  exceeded bound, and `2` for an invalid or incomplete comparison or malformed/mismatched
  exceptions or probe definitions (diagnostic on stderr, empty stdout).
- **Gameplay probes (`--probes <file>`):** Reviewed probes live separately from
  detector code, answer keys, and git-ignored benchmark art (default optional location:
  `probes/probes.json`; pass `--probes <file>` to use any file). A probe file has a
  versioned JSON object (`"version": 1`, `"probes": [...]`) where each probe has a unique
  `"id"`, `"case"`, and `"kind"` (sight, enclosure, and portal probes specify grid-unit
  `"from"` and `"to"` coordinates and `"expected"`, plus `"portals"` — `"closed"`, `"open"`,
  or `"default"` — for sight and enclosure probes):
  - **Sight (`"kind": "sight"`):** `"expected"` is `"clear"` or `"blocked"`. Tests exact
    segment intersections against structural walls and closed portal bounds, ignoring
    object outlines, open portals, and wall-scoring tolerances.
  - **Enclosure & passages (`"kind": "enclosure"`):** `"expected"` is `"sealed"` or
    `"reachable"`. Tests exact 2D free-space connectivity (including routes that turn
    corners and small real gaps) against structural walls and closed portal bounds,
    ignoring object outlines and wall-scoring tolerances. Use explicit expectations for
    sealed rooms (`"sealed"` with `"portals": "closed"`) and intended open passages
    (`"reachable"` with `"portals": "closed"` so false closed portals fail). Failed
    probes report a blocker-free witness path for an escape or measured obstruction
    evidence (point, segment, distance, wall vs. portal) for a blocked route.
  - **Portal connections & two-state operation (`"kind": "portal"`):** `"expected"` is
    `"operable"` (no `"portals"` field needed). Checks that a portal actually intersects
    the designated crossing (reporting a missing expected portal explicitly), that every
    endpoint of the matched portal touches a structural wall within numeric precision
    (`1e-6` grid, including T-junctions along a wall segment, without forgiving gaps via
    centre-match or wall-scoring tolerances), and runs a two-state crossing test along
    the same line: **blocked** with portals closed and **clear** with portals open (so an
    uncut structural wall spanning an open doorway fails even when portal centre matches
    succeed). Failed endpoints, measured gap distances, and obstructed crossings are
    marked on aligned overlays and reported in text, JSON, and regression verdicts
    independently of portal match counts.
  Results appear for both strategies and Auto in text, JSON, `report.json` and
  `geometry.json`; failed probes, witness paths, intersections, gaps, detached endpoints,
  and obstructions are marked on aligned overlays with a distinct legend. During
  `--compare`, probes are matched by ID independently of wall metrics: newly failed
  probes return exit code `1`, existing failures remain visible on a passing
  self-comparison, and missing or modified probe definitions exit `2`. To add or review a
  probe, inspect the battlemat and answer key in grid units, record the intended gameplay
  expectation (not the current detector's output), render overlays to verify the evidence
  and markers, and re-create the reference when changing probe definitions.
- **Fog previews and painted wall visibility (`--fog`):** requires `--render` (otherwise
  exits `2` with an error on stderr and empty stdout). Configured as `"kind": "visibility"`
  entries in the probe file, each specifying `"id"`, `"case"`, interior `"viewpoint"`
  (`[x, y]` in grid units), `"portals"` (`"closed"`, `"open"` or `"default"`), non-empty
  `"faces"` (each `{"from": [x1, y1], "to": [x2, y2]}` defining a 1D segment or 2D painted
  wall face rectangle in grid units), `"min_visible_fraction"` (`0.0` to `1.0`), optional
  `"sample_step"` (default `0.25` grid), and `"beyond"` (grid-unit points beyond the wall
  that must remain hidden). Visibility probes sample strictly interior points on each
  painted face, report visible fraction against the required minimum, and separately verify
  that every `"beyond"` point is blocked by structural walls or active portals — judged
  against probe expectations rather than answer-key wall F1. With `--fog`, each configured
  viewpoint saves matched, aligned previews under `<case>/fog/<id>/` (`key.png`,
  `floor-boundary.png`, `paired-edges.png`) using identical portal states, battlemat
  extent, confirmed grid scale, and legend. Areas outside the 2D visibility polygon are
  darkened, failed face samples and leaked sight lines are marked in red, and every preview
  is labelled as a **line-of-sight simulation (not a VTT screenshot)** — use it to compare
  whether painted brickwork stays visible without leaking past the wall, not as a pixel
  capture of a specific VTT renderer. Cases with no configured viewpoints are reported
  explicitly in text output, `report.json`, JSON results, and stderr without polluting
  `--json` stdout.
- The summary retains the auto-picked strategy's combined wall score (0.3 grid tolerance)
  and portal matches (0.75 grid). Lights are scored once per map (1 grid), only where
  the answer key has lights. Full-precision scores are stored in JSON and `report.json`
  and rounded only for text display.
- Grid choices are compared with the answer-key grid at the battlemat's resolution.
  Draft detection uses that grid even when none of the choices match.
- Each strategy also scores structural walls and object outlines separately against
  **the same answer-key walls**. High outline recall can indicate misclassified walls.
- Near misses count dangling structural wall ends within half a grid of another wall,
  excluding joins and portal ends. Max dent measures how far a short step (up to half
  a grid) beside a draft portal end strays from the adjoining straight wall. The run
  must be at least half a grid long; turns over 45° are treated as corners.
