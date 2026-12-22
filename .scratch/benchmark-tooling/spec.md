# Spec: Benchmark tooling

Status: resolved

## Problem

The GM needs walls that block sight and movement without hiding the battlemat.
On Weeping Crypt a wall F1 rounded to 1.000 hid a gap of about 0.29 grid.
On Bone Crypt, revealing the upright brickwork lowered F1 from 1.000 to
0.749 because the answer key puts walls at the base. Neither score alone
answers whether the draft is usable. Reviewers also had to recreate overlays
and fog previews for each run.

## User stories

- As a developer, I can compare a candidate with a known run and identify the
  battlemat, strategy and metric that regressed, even if Auto switched strategies.
- As a reviewer, I can inspect the exact draft that was scored against the
  battlemat and answer key without writing a rendering script.
- As a GM, I can see whether rooms remain enclosed, doors work, passages stay
  open and painted wall faces remain visible.

## Command and outputs

Extend [the existing runner](../../scripts/benchmark.ps1). Preserve no-flag
behavior, `--json`, `--benchmark` and `ENRICH_UVTT_BENCHMARK`. Example from
the repo root, with the first run made on the reference revision:

```powershell
.\scripts\benchmark.ps1 --render benchmark\reference --fog
.\scripts\benchmark.ps1 --case 05 --compare benchmark\reference --render benchmark\candidate --fog
```

- `--case` accepts a full case ID or unique numeric prefix, repeatable.
  Reject unknown or ambiguous selectors. Otherwise run the existing suite.
  Keep core, extra and generator results separate.
- `--render <directory>` saves a versioned `report.json` and one folder per
  case with `input.png`, `key.png`, `floor-boundary.png`, `paired-edges.png`
  and `geometry.json`. Record the Auto selection. Store the exact grid-unit
  geometry used for scoring so comparisons never rerun an old detector.
  Never overwrite the reference. Keep artwork and derived images local in
  the ignored benchmark area, including when running from a worktree.
- Use the same image, extent, scale and legend for each overlay. Distinguish
  structural walls, object outlines, portals, lights and marked defects.
  Use the confirmed grid computed from source width and key map size, not
  the key image resolution or the detector's first grid suggestion.
- `--fog` requires `--render`. For each configured viewpoint save the key
  and both drafts masked to the visible region, with the same portal states.
  Label these as line-of-sight simulations, not VTT screenshots. Report
  missing viewpoints explicitly. Keep machine-readable stdout free of logs.

## Regression checks

`--compare <reference directory>` compares selected cases by ID, both named
strategies independently and Auto against the previous Auto. Show old value,
new value, signed delta and verdict in text and JSON. Include revision, input
and key fingerprints, confirmed grid, scoring tolerances and probe version.
Reject incompatible reports rather than comparing different inputs.

- Compare unrounded structural and combined wall precision, recall and F1;
  matched, missed and extra portals; near-miss ends and maximum dent.
  Keep the existing geometric scoring rules. Report grid choices, outlines,
  lights and strategy switches alongside the comparison.
- By default fail on any lower wall metric or matched count, higher missed
  or extra count, more near-misses, larger dent or newly failed gameplay
  check. Never average away a regression. Report existing failures too.
- Allow only explicitly reviewed exceptions scoped to reference, case,
  strategy, metric and permitted bound, with a reason. Show accepted changes
  separately; a wall-score exception cannot excuse a leak or a false portal.
  Never edit the key or automatically promote a candidate to reference.
- Exit 0 for a complete passing comparison, 1 for regressions and 2 for
  invalid or incomplete comparisons, including a missing selected case.
  A normal non-comparison run retains the existing missing-file skip behavior.
  A focused run is not a full-suite pass.

## Gameplay checks

Keep explicit, reviewed probes in grid units separate from the detector and
the answer key. Give each probe an ID, expected result and coordinates.
Record failures with measured distances or a witness path on the overlay.
Use structural wall segments and portal bounds, not optional object outlines.
Do not close gaps using the wall-scoring tolerance.

1. **Enclosure:** test whether an interior point can reach a designated
   exterior point through free space with portals closed. Test specified
   open passages for connectivity as well. Do not assume every room is sealed.
2. **Sight:** test specified clear and blocked sight lines against segment
   intersections. Report gaps even when rounded F1 is unchanged.
3. **Portals:** check each intended endpoint touches its wall within numeric
   precision, including T-junctions. Across a doorway, verify a blocked
   crossing when closed and a clear crossing when open. A wall left across
   the opening fails even if portal centres match.
4. **Visibility:** sample designated painted faces from interior viewpoints.
   Report the visible fraction against each probe's minimum and check that
   points beyond the wall remain hidden. Assess this independently of key F1.

## Acceptance

- Synthetic tests run without local art: a sealed room vs a small gap, an
  open passage vs a false portal, a detached door end, a blocked open door,
  and a painted face visible only after the structural wall moves.
- Test report round trips, image alignment at differing resolutions, exact
  case selection, Auto switches, a regression hidden by rounding, a bounded
  exception, missing inputs and incompatible references. Verify exit codes.
- On local art, compare a reference with itself across all five core cases:
  no deltas. Inspect 01's connector gaps, 04's divider and five openings,
  and 05's nine painted brick runs and four open passages. Show that a
  known defect is reported even when it is already in the reference.
- Document the commands and review procedure. Benchmark runs remain opt-in;
  the full commit hook must not require licensed art. No detector, editor,
  importer, answer-key or grid-lattice changes are part of this spec.

## Comments

**2026-12-19:** Tickets 01–08 implemented and resolved on `benchmark-tooling` at `627aacd` (including Astra code review fixes `9ee5fd8` and `627aacd`).

- Automated suite: 364 tests passed without licensed art.
- Clean revision `627aacd` full core 01–05 comparison (`benchmark\bt-verified-reference` vs `benchmark\bt-verified-candidate`): exit 0, byte-identical reports, 165 unchanged metrics, 105 passed and 57 existing failures, no regressions, 59 PNGs each (including 39 fog previews).
- Focused case 05 comparison: 33 unchanged metrics, 43 passed and 14 existing failures across all three strategies.
- No licensed artwork or rendered outputs committed.
