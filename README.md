# map-to-uvtt

Turn a PNG, JPG or WebP battlemat into a Universal VTT (`.uvtt`) file.
map-to-uvtt detects the grid, walls, portals (doors and windows) and lights.
You review the draft in your browser. The battlemat stays on your computer.

## Start the editor

### Windows 11 x64

1. Download the Windows ZIP (`map-to-uvtt-vX.Y.Z-windows-x64.zip`) from the
   [latest release](https://github.com/imbattable/map-to-uvtt/releases/latest).
   If there is no public release yet, [run from source](#run-from-source).
2. Select **Extract All**. Keep the files together in the extracted folder.
3. Double-click `map-to-uvtt.exe`. The editor opens in your browser.

You do not need Python, a terminal or administrator rights. If Windows blocks
the unsigned pilot, report the warning. Do not disable security checks.

### Run from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
From the repository root, run `uv run map-to-uvtt` (Python 3.12 or later).
To install the command instead, run `uv tool install .`, then `map-to-uvtt`.

<details>
<summary>Command-line options</summary>

Use `map-to-uvtt` or, in the Windows ZIP, `map-to-uvtt-cli.exe`.

- Add a battlemat path to open it directly: `uv run map-to-uvtt crypt.png`.
- Use `--no-browser` to print the address instead of opening a tab.
- The server listens only on `127.0.0.1`. If port `8765` is busy, use `--port 8766`.

If the browser does not connect within 60 seconds, start the editor again.

</details>

## Create a UVTT file

Use a battlemat of at most 100 MB and 100 megapixels. Neither edge can exceed
16,383 pixels. The editor uses the image's EXIF orientation. If this swaps
the width and height, the editor cannot find drafts saved before this change.

At least one grid square must fit in the image. If detection would exceed
100 megapixels at 40 pixels per square, choose a larger grid size.

1. Drop a battlemat into the editor or use the **Battlemat** file picker.
2. Choose a grid size or enter the number of pixels per square. The editor
   uses dimensions such as `14x12` in the filename as a hint if they fit
   both image axes and no clear drawn grid takes priority. Select
   **Confirm grid** to detect walls, portals and lights.
3. Check the draft against the battlemat. Correct any mistakes, then select
   **Sign off walls**, **Sign off portals** and **Sign off lights**.
4. Select **Export**. Choose **Smoke & Spectre** for Owlbear Rodeo (the
   default) or **Foundry** (import untested). Review the summary and select
   **Download**. For example, `crypt.png` becomes `crypt-smoke.uvtt` with
   the default target.

After import, use **Enable Window** in Smoke & Spectre for windows, which
arrive as open doors. If you use a hex grid, set it in your VTT after import.
UVTT stores only square grids.

### Edit the draft

- **Grid and scale:** A new grid size keeps the wall strategy but discards
  all edits and sign-offs. **Undo** restores the previous grid and draft.
- **Wall strategy:** The editor picks one automatically. Try **Floor outline**
  for a plain background or **Wall centrelines** for thick drawn walls.
  Switching replaces walls, object outlines and portals, but keeps lights.
- **Object outlines:** Use **Draw wall**, then **Select** the line, not a
  point. Choose **Object outline** in the popup or **Structural** to switch
  back. Only structural walls can host portals.
- **Portals:** Drag a portal end at a doorway to move the adjoining wall ends
  with it. A portal within a wall slides along it. Hold **Alt** to move only
  the portal end. **Undo** restores the portal and walls together.

<details>
<summary>How detection places walls and portals</summary>

With **Floor outline** (`floor-boundary`), walls sit 0.1 of a grid square
beyond the floor edge. On a plain background, the detector straightens
rectangular rooms without snapping them to the grid. It keeps the original
contour if a straight wall would cross the floor. On pixel art with a distinct
repeating two-colour floor pattern, it can follow grid edges and leave the
full painted face of a north wall visible.

With **Wall centrelines** (`paired-edges`), the detector follows the middle
of straight and curved walls. Gaps between them can indicate portals.
On closed networks of thick dark walls, repeated light inserts can also
indicate doors or windows between grid lines.

Only closed loops up to two grid squares across qualify as object outlines.
A detected portal cuts the nearest straight structural wall that spans both
ends. Otherwise, it stays freestanding.

</details>

### Close or update the editor

Start the same version again to open another battlemat in a separate tab.
For files with the same name and pixel dimensions, only the first tab updates
the saved draft. Other tabs keep their edits on reload but lose them on close.

**Export your changes before you close the tabs.** The server stops
15 seconds after you close the last editor tab.

To update on Windows, select **Updates** beside the version number. Extract
the new ZIP to a separate folder. Quit the old version and wait 15 seconds
before starting the new one. Check the version number. Keep the old folder
so you can switch back. Store battlemats outside both folders.

## Develop

[Glossary](GLOSSARY.md) | [Design decisions](docs/adr/) | [Smoke & Spectre import check](docs/smoke-import-check.md)

### Checks

On Windows, install PowerShell 7 (`pwsh`) for `scripts\check.cmd`, the Git
hooks and `scripts\merge-ticket.ps1`.

Run `uv sync` to install dependencies, including Deno. You do not need Node.js.
Install Chromium once with `uv run playwright install chromium`. On Red Hat 9,
also run `uv run playwright install-deps chromium` with root privileges.

- Windows: `.\scripts\check.cmd`
- Red Hat 9: `bash scripts/check.sh`

Both commands run Ruff, Pyright, Deno checks and tests, the
[glossary check](scripts/check_glossary.py) and pytest (including Playwright).
No benchmark art is required. For detection and benchmark tests only, add
`--detect` to either command or run `uv run python scripts/check.py --detect`.

To run all checks before each commit and merge commit, run
`git config core.hooksPath .githooks` once per clone.

<details>
<summary>Build and publish a Windows release</summary>

Update the version in `pyproject.toml` and refresh `uv.lock`. The build downloads
the OpenSSL and libffi licence texts from `raw.githubusercontent.com` and checks
their hashes. When you change the Python runtime, check the versions and hashes
in `scripts/package_windows.py`. From the repository root on Windows x64, build
and test the ZIP in PowerShell:

```powershell
uv run --locked playwright install chromium
$env:UV_PROJECT_ENVIRONMENT = 'build\.venv'
uv run --locked --no-dev --group package scripts\package_windows.py
Remove-Item Env:UV_PROJECT_ENVIRONMENT
$env:MAP_TO_UVTT_ZIP = "dist\map-to-uvtt-v$(uv version --short)-windows-x64.zip"
uv run --locked pytest tests\test_e2e.py -k portable_zip
Remove-Item Env:MAP_TO_UVTT_ZIP
```

Push the matching `vX.Y.Z` tag. The [Windows workflow](.github/workflows/windows-release.yml)
runs the same [checks](.github/workflows/checks.yml) as branch pushes and
pull requests. If they pass, it builds and tests the ZIP and creates a
**draft** GitHub release.

1. Confirm distribution rights for the app, Python, libraries and native
   binaries. Check `notices` in the ZIP and add any missing notices.
2. Test the downloaded ZIP on a clean Windows 11 x64 system without Python.
   As a standard user, launch the editor, open a battlemat, export, quit,
   update and switch back to the old version.
3. Limit unsigned builds to the pilot. Resolve launch blocks before wider use.
4. Check that the repository is public. After publication, sign out and
   verify that you can download the latest release.

</details>

## Benchmark scoring (Windows only)

Supply your own battlemats and answer keys. Git tracks only the
[case manifest](benchmark/manifest.md) under `benchmark/`. Keep the images,
keys and renders there. From a worktree, set `--benchmark` or
`MAP_TO_UVTT_BENCHMARK` to the main checkout's `benchmark` folder.

To build a benchmark set with a coding agent, use
[`/benchmark-scout`](.github/skills/benchmark-scout/SKILL.md) to find pairs,
[`/benchmark-ingest`](.github/skills/benchmark-ingest/SKILL.md) to check
rights and alignment, then
[`/benchmark-evaluate`](.github/skills/benchmark-evaluate/SKILL.md) to score
the pairs and review overlays.

To compare one case, put the Bone Crypt files in the locations listed in
the [runner](scripts/benchmark/runner.py). Run these commands from the
main checkout:

```powershell
# Before the change
.\scripts\benchmark.ps1 --case 05 --render benchmark\reference --fog

# After the change
.\scripts\benchmark.ps1 --case 05 --compare benchmark\reference --render benchmark\candidate --fog
```

Use a fresh folder under `benchmark/` for each `--render`. Repeat `--case`
with full IDs or unique numeric prefixes, or omit it to run all cases.
The runner skips missing battlemats or keys unless you use `--compare`,
which requires every selected case. Use `--json` for JSON on stdout.

See the [validation guide](docs/benchmark-validation.md) for the full
workflow, visual checks, exit codes and known failures on the five core maps.

<details>
<summary>Scores and comparisons</summary>

The runner reports core, extra and generator cases separately. It checks
grid choices against the answer key, then uses the key's grid for detection.
It scores `floor-boundary`, `paired-edges` and the automatic choice (`auto`)
separately, even when the automatic choice changes between runs.

- **Walls:** The tolerance is 0.3 grid squares. Structural walls and object
  outlines use the same answer-key walls. High outline recall can mean that
  the detector mistook walls for objects.
- **Portals and lights:** The tolerances are 0.75 squares for portal centres
  and one square for lights. The runner scores lights once per battlemat,
  only if the answer key includes lights.
- **Near misses:** Unjoined structural wall ends within half a square
  of another wall, excluding portal ends.
- **Max dent:** The largest sideways step beside a portal end.
  The step must be at most half a square and the adjoining straight run at
  least half a square. Turns over 45 degrees count as corners.

`--render` saves one `report.json` per run and a `geometry.json` with aligned
overlays per case. `--compare` reads the saved report without rerunning the old
detector. It compares unrounded wall precision, recall and F1, portal matches,
misses and extras, near misses and max dent. A gain in one metric cannot
cancel a regression in another.

</details>

<details>
<summary>Gameplay probes and reviewed exceptions</summary>

Use the [default probes](probes/probes.json) or pass `--probes <file>` with
the same format. Use grid coordinates. Each probe has a unique `id`, a `case`
and a `kind`:

- `sight` tests a straight line (`clear` or `blocked`).
- `enclosure` tests whether a route exists, even around corners (`sealed`
  or `reachable`).
- `portal` requires an `operable` portal. Both ends must touch a structural
  wall within `1e-6` grid squares. The crossing must be blocked when the
  portal is closed and clear when it is open.
- `visibility` checks the visible fraction of painted wall faces from a
  `viewpoint`. All `beyond` points must stay hidden. Use `--fog` with
  `--render` for line-of-sight simulations, not VTT screenshots.

Set expectations from the battlemat and answer key. Inspect the overlays
and create a new reference when you change probes. The runner reports
existing failures. Any new failure counts as a regression.

Use `--exceptions <file>` only with `--compare`. Each entry in
`{"version": 1, "exceptions": [...]}` needs `reference` (the saved revision),
`reference_fingerprint` (copy it from the comparison), `case`, `strategy`,
`metric` (such as `structural_walls.recall`), `bound` and `reason`. The bound
is a minimum for higher-is-better metrics and a maximum otherwise. An exception
covers only that metric, case, strategy and reference. It cannot excuse a
failed probe. Never edit an answer key or overwrite a reference.

</details>

## Credits

See [detection credits](docs/detection-credits.md) for the projects that informed grid, wall and portal detection.
