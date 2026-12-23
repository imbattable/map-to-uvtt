# Benchmark validation procedure and core-battlemat findings

Repeatable local workflow for validating detection changes across the five core
battlemats (`01-weeping-crypt` through `05-bone-crypt`) using reviewed gameplay
probes (`probes/probes.json`). All benchmark art and rendered previews stay
local and git-ignored; normal automated checks (`scripts\check.cmd`) never
require licensed art.

## 1. Local workflow

### From the main checkout

```powershell
# 1. Capture a reference on the base revision (includes overlays and fog previews)
.\scripts\benchmark.ps1 --render benchmark\reference --fog

# 2. Focused rerun on one battlemat while iterating (never overwrites reference)
.\scripts\benchmark.ps1 --case 05 --compare benchmark\reference --render benchmark\candidate-05 --fog

# 3. Full five-core-battlemat comparison before review
.\scripts\benchmark.ps1 --case 01 --case 02 --case 03 --case 04 --case 05 --compare benchmark\reference --render benchmark\candidate --fog
```

Use a fresh subdirectory inside `benchmark\` for each `--render` run; the runner
refuses to overwrite an existing non-empty directory (exit code `2`) and never
promotes a candidate to reference automatically.

### From a git worktree

Benchmark art lives only in the main checkout's git-ignored `benchmark\` folder.
Pass `--benchmark` or set `MAP_TO_UVTT_BENCHMARK` so the runner finds both the
local art and the worktree's tracked `probes\probes.json`:

```powershell
$bench = Join-Path (Split-Path (git rev-parse --path-format=absolute --git-common-dir)) benchmark
.\scripts\benchmark.ps1 --benchmark $bench --case 01 --case 02 --case 03 --case 04 --case 05 --render "$bench\reference" --fog
.\scripts\benchmark.ps1 --benchmark $bench --case 01 --case 02 --case 03 --case 04 --case 05 --compare "$bench\reference" --render "$bench\candidate" --fog
```

### Visual review procedure

1. Inspect `<out>\<case>\input.png`, `key.png`, `floor-boundary.png`, and
   `paired-edges.png` side by side. All four share the battlemat pixel extent,
   confirmed grid, and legend.
2. Check red defect markers (witness escape paths, detached portal ends,
   obstructed crossings, and failed sight checks) on both strategies, even when
   rounded wall F1 looks high.
3. Inspect `<out>\<case>\fog\<probe-id>\` (`key.png`, `floor-boundary.png`,
   `paired-edges.png`). These are **line-of-sight simulations (not VTT
   screenshots)** using identical portal states so you can compare whether
   painted wall faces stay visible without leaking past the wall.

## 2. Known defects vs. regressions

- **Exit `0` (PASS):** Complete comparison with no metric regressions and no
  newly failed probes. Pre-existing probe failures are still printed as
  `EXISTING FAILURE` in text and JSON so known defects stay visible even on a
  zero-delta self-comparison.
- **Exit `1` (REGRESSION):** Any unrounded metric regressed on `floor-boundary`,
  `paired-edges`, or `auto`, any previously passing probe failed, or an
  exception bound was exceeded. Gains elsewhere never cancel a regression.
- **Exit `2` (INVALID / INCOMPLETE):** Missing selected case, incompatible
  reference (different input/key fingerprint, grid, tolerances, or changed probe
  definitions), existing non-empty `--render` target, `--fog` without
  `--render`, or malformed/mismatched `--exceptions`.
- **Reviewed exceptions (`--exceptions <file>`):** Scoped to exact reference
  revision, immutable `reference_fingerprint` (SHA-256 of the canonical reference
  `report.json` content, including `+dirty` references), case, strategy, metric,
  and numeric bound with a reason. A wall-F1 exception cannot excuse a sight
  leak, detached portal, or blocked passage.

## 3. Troubleshooting missing art

- Normal checks (`scripts\check.cmd`, `uv run python scripts/check.py --detect`)
  run only synthetic tests and never require `benchmark\core\*`.
- In a non-comparison benchmark run, missing battlemat or answer-key files are
  reported as skipped.
- In a `--compare` run, missing selected art exits `2` rather than silently
  skipping. Verify `--benchmark` or `MAP_TO_UVTT_BENCHMARK` points to the main
  checkout's `benchmark\` folder containing `manifest.md` and `core\`.

## 4. Core-battlemat validation findings

Baseline self-comparison across all five core battlemats with
`probes\probes.json` (version 1): **exit `0`**, **165/165 unrounded metrics
unchanged** (zero deltas across `floor-boundary`, `paired-edges`, and `auto`),
**0 regressions**, **105 passed probes**, and **57 pre-existing failures**
reported in both runs.

| Case | Auto strategy | Auto wall F1 (P / R) | Portals (M/Miss/Extra) | Auto probes | Key findings |
|---|---|---|---|---|---|
| `01-weeping-crypt` | `floor-boundary` | `1.000` (`1.000` / `0.999`) | `11 / 0 / 0` | `4/10` pass (`6` known defects) | Wall F1 rounds to `1.000` and all 11 portals match, yet probes expose enclosure leaks in the NW and SW-lower chambers and detached portal ends (0.080–0.093 grid max gap) on all four checked connector doors. Open NW-to-NE-mid passage and SW visibility pass. |
| `02-sixth-facet` | `paired-edges` | `0.899` (`0.823` / `0.992`) | `4 / 2 / 6` | `7/11` pass (`4` known defects) | Main hall and NW room enclosures hold and four doors are connected and operable (`nw`, `south-main`, `center`, `se`). Known defects remain visible: a spurious interior wall fragment blocks `02-sight-main-hall-clear` and `02-visibility-main-hall`, and `02-portal-sw-interior-door` plus `02-portal-south-window` are missing. |
| `03-hollow-deeps` | `floor-boundary` | `0.953` (`0.910` / `1.000`) | `0 / 0 / 0` | `5/5` pass | Outer cave perimeter stays sealed, the north-to-south cave route around the central pillar stays reachable, the rock pillar blocks sight into its interior, and the south cavern visibility check across the pillar's southern rock ledges passes (`100.0%`) with zero leaks. |
| `04-lake-tower` | `paired-edges` | `0.923` (`1.000` / `0.858`) | `5 / 0 / 0` | `9/9` pass | Circular outer wall and `x=14` interior divider both seal with portals closed, divider sight is blocked, all five portals (interior divider door, south entrance, NW/NE/SE curved-wall windows) are connected and operable in both states, and east-room visibility passes. |
| `05-bone-crypt` | `floor-boundary` | `0.749` (`0.744` / `0.754`) | `0 / 0 / 0` | `19/19` pass | Perimeter stays sealed, all four open passages (`nw`, `ne`, `sw`, `se`) stay both reachable (`enclosure`) and directly unobstructed (`sight`) with portals closed (no false portals), and all nine painted upright north brick runs achieve `100.0%` visibility with zero beyond-wall leaks. |

### Score vs. visibility trade-off

- **High F1 hiding real defects (`01-weeping-crypt`):** `floor-boundary` scores
  `1.000` rounded wall F1 and `11/11` portals, but the 0.3-grid wall tolerance
  and 0.75-grid portal-centre tolerance hide detached connector ends and room
  enclosure leaks. Exact-geometry enclosure and portal probes surface these
  defects immediately.
- **Reachability vs. direct passage checks (`05-bone-crypt`):** Enclosure
  `reachable` probes test free-space connectivity between two points, which on
  `paired-edges` can still pass via an exterior detour when outer walls have
  gaps even if a false portal or wall blocks the passage itself. Pairing each
  `05-passage-*` reachability probe with a direct `05-sight-passage-*` clear
  sight probe across the passage immediately catches those obstructions on
  `paired-edges` (blocked at `x=5.00` and `x=20.00`) while confirming
  `floor-boundary` leaves all four passages unobstructed.
- **Lower F1 reflecting better visibility (`05-bone-crypt`):** The answer key
  places north walls along the floor base, which hides all nine painted brick
  runs (`0%` visible on the answer key). `floor-boundary` shifts those north
  walls 1.0 grid north to the far edge of the upright brickwork, lowering
  answer-key wall F1 to `0.749` while passing all `19/19` gameplay probes
  (`100.0%` visibility across all nine brick runs with zero beyond-wall leaks).
  Reviewers therefore evaluate wall F1 and visibility probes independently
  rather than treating lower F1 on Bone Crypt as a defect.
