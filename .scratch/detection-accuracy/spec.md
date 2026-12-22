# Spec: Portal, grid and light accuracy

Status: resolved

## Final results

All gates passed on 19 verified exports. Auto matched all 111 portals without
extras; 37/37 sampled crossings operated correctly. All 12 eligible candidates
ranked the correct grid first. All 15 scored light checks passed. No new probe
failures; three existing core Auto failures remain. Review fixes left all 145
rendered PNGs and 19 geometry files identical to the combined run.

Four candidate comparisons still exited 1 against baseline: both Cinder exports
had deeper maximum wall dents, Izudin ground lost wall precision and Izudin
basement had more near misses. These did not breach candidate gates. No waivers
or promotions. Local evidence: `benchmark/da-20261220/da08-combined/review.md`
and `benchmark/da-20261220/da-review/review.md`.

## Problem

The GM needs a draft that takes less work to correct. The 2026-12-20 local
evaluation found that Cinder Sanctum matched only one or two of twelve portals
despite wall F1 above 0.987. Izudin Mansion's ground floor added 48 false
portals. Bone Crypt matched all twelve lights but added 22. Only three of
twelve eligible exports ranked the correct grid first.

These are absolute results, not regressions. The 14 exports represent five
layouts or floors, not 14 independent examples. None had gameplay probes.
Auto chose the better wall F1 on every export; do not redesign wall detection.

## Scope

Improve local Python detection in three independently measurable passes:
portals, then grid ranking, then lights. Keep the current editor, manual grid
confirmation, wall strategy choices and GM sign-off. No model downloads.
Use image evidence that generalizes: never branch on a filename, case ID,
fingerprint or known map layout. Keys and probes are for evaluation only.
Change wall geometry only where necessary for portal attachment and operation.

## Before changing detection

1. Use the five core cases in the [manifest](../../benchmark/manifest.md)
   and the 14 ready pairs from the local `.scratch/benchmark-ingest/2026-12-20.md`.
   The exploratory findings are in `.scratch/benchmark-evaluate/2026-12-20.md`.
   These reports and licensed inputs are intentionally absent from fresh clones.
   Verify hashes and use the [evaluation skill](../../.github/skills/benchmark-evaluate/SKILL.md)
   for process-local registration. Keep the default case list unchanged.
2. Retain existing core probes. Prepare a separate, git-ignored local probe
   file for representative candidate cases. Review locations against the
   battlemat and key before freezing them. Cover narrow Cinder connectors,
   Guard Room's east door, Izudin single and double doors, adjacent walls,
   open passages including Bone Crypt's side openings, and painted wall
   visibility. Reuse grid coordinates across aligned exports where applicable.
   Record the case IDs and expected outcomes, including any key limitations.
3. Capture fresh references on the unchanged detector with those probes,
   following the [validation guide](../../docs/benchmark-validation.md).
   Record revision, dirty state, commands, case IDs, probe files, grid choices,
   metrics, known failures and render paths. Use fresh ignored output directories
   and identical inputs, keys, probes and tolerances for comparisons. Confirm
   self-comparison is complete. The earlier probe-free renders are not references.
   Missing or incompatible evidence is incomplete, not a pass.

## Pass 1: Portals

**Every Auto draft must match every keyed portal exactly once, with zero
misses and zero extras.** Use the existing one-to-one centre matcher and
0.75-grid tolerance. Count doors and windows alike; classifying them is out
of scope. A matching count alone is insufficient.

| Battlemat | Exports | Required matches per export |
|---|---:|---:|
| Core 01 Weeping Crypt | 1 | 11 |
| Core 02 Sixth Facet | 1 | 6 |
| Core 03 Hollow Deeps | 1 | 0 |
| Core 04 Lake Tower | 1 | 5 |
| Core 05 Bone Crypt | 1 | 0 |
| Cinder Sanctum, 70 px, with and without grid | 2 | 12 |
| Izudin Mansion, ground | 1 | 53 |
| Izudin Mansion, basement | 1 | 7 |
| Guard Room, 16 px and both 128/140 px variants | 5 | 1 |
| Bone Crypt, 16 px and both 128/140 px variants | 5 | 0 |

Require selected Auto door probes to pass: both ends touch structural walls,
the closed door blocks the crossing and the open door clears it. Check nearby
sight lines and passage clearance separately. Report verified operation only
for probed doors. Preserve a wall or opening when evidence is ambiguous rather
than inventing a portal. An unresolved miss still fails the target.

## Pass 2: Grid ranking

The first suggestion must equal the confirmed scale on **12/12 eligible
candidate exports**: Cinder 70, Izudin 100 and Tiny Maps 128 or 140 px per
grid, including drawn grids. Resolve half-scale ambiguity without always
preferring the larger spacing. Preserve correct first choices on core and
keep every currently offered correct core scale available.

Retain the 50 px automatic minimum. Manually confirm the two 16 px originals
for portal and light stress tests. Record top choice and alternatives separately
from draft scores: the runner uses confirmed scale, so draft improvements cannot
demonstrate better grid ranking.

## Pass 3: Lights

Check positional matches explicitly per export, with the existing one-grid
tolerance. Allow at most one lost match from the observed baseline where
specified, not one per iteration. The same Bone Crypt rule applies to core 05.

| Battlemat | Minimum matches | Maximum extras |
|---|---:|---:|
| Guard Room, each variant | 3 of 4 | 1 |
| Bone Crypt, every variant including core | 11 of 12 | 5 |
| Izudin Mansion, ground | 31 of 42 | 1 |
| Izudin Mansion, basement | 7 of 7 | 0 |

Protect all other scored core light counts: no fewer matches or more extras
than the fresh reference. Keys without lights are unscored, not perfect.
Inspect coffin crosses, shelves and banners as false positives alongside real
flames. Do not change the scoring tolerance to meet a target.

## Acceptance and handoff

- For each pass, add focused synthetic behavior tests that fail before the fix.
  Include counterexamples such as an unobstructed passage beside a real door,
  a genuine smaller grid beside a half-scale ambiguity, or decorative highlights
  beside light sources. Automated tests must run without local art.
- Compare all five core cases at full precision for both strategies and Auto.
  Preserve the [existing regression rules](../../docs/benchmark-validation.md),
  including narrowly reviewed exceptions and no newly failed probes. Never
  waive a hard target. Check grid and light requirements explicitly.
- Report both strategies on all 14 candidates. Gate on Auto targets and no
  newly failed Auto probes. Distinguish those failures from pre-existing ones.
  Inspect input, key, both drafts and available fog previews alongside scores
  using repository review routing. Keep generator, extra and core results
  separate. Do not average away failures or count repeated exports as new maps.
- Recheck earlier gates after each subsequent pass. Record per-case before/after
  evidence, commands, exit codes, visual findings and unresolved risks in local
  reports. Keep assets, local probes, reports and render bundles out of Git.
- If a pass misses a target, stop that pass for review. Provide the best measured
  result and specific blocking examples. Do not lower targets, retune keys or
  promote a failed candidate. Continue independent passes from a clean baseline;
  the overall effort is complete only when the combined result meets every gate.
