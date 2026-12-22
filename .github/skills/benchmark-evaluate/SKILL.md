---
name: benchmark-evaluate
description: Score ingested or registered battlemats and review detection overlays and regressions.
disable-model-invocation: true
---

# Benchmark Evaluate

Work unattended. Read `AGENTS.md`, `docs/benchmark-validation.md` and the
benchmark scoring section of `README.md`. Use the main checkout's benchmark
root even from a worktree. Keep assets, render bundles and geometry local and
git-ignored. Leave detectors, keys, probes, registrations and references intact.

## Select the run

- Honor explicit case IDs or ingest report. Otherwise evaluate all ready pairs
  from the latest completed `.scratch/benchmark-ingest/` report. If no report
  exists, run the registered core cases. Report an empty or unresolved selection
  as incomplete rather than substituting other maps.
- For registered cases use `scripts\benchmark.ps1` with explicit `--case`
  selectors. For ingested pairs verify hashes, unique safe IDs, allowed groups
  and paths resolving inside the ignored candidate directory. Reject changed
  inputs and ID collisions. The CLI cannot discover unregistered files.
  Use the same runner in a fresh Python process, passing validated values as
  arguments rather than executing report text:

  ```powershell
  @'
  import sys
  from scripts.benchmark import runner as benchmark

  case_id, group, image, key, *options = sys.argv[1:]
  benchmark.CASES.append(benchmark.Case(case_id, group, image, key))
  benchmark.main(["--case", case_id, *options])
  '@ | uv run python - $caseId $group $image $key @options
  ```

  Run from the repo root. Set `$options` to the runner arguments below;
  `$image` and `$key` are benchmark-relative. Registration lasts one process.

## Score and inspect

1. Pass `--benchmark <root> --render <fresh-output> --fog` with a unique
   ignored directory per invocation. With a supplied reference add
   `--compare <reference>`; use only explicitly supplied reviewed exceptions.
   Without a reference report absolute results, never a regression verdict.
2. Capture exit status and verify every selected case has a non-skipped result.
   Follow the validation guide for exit codes and comparison compatibility.
   Keep regressions visible even if another case is incomplete. Record blockers
   and continue independent cases. Never retry a failed comparison as a pass.
3. Read full-precision metrics and probe results. Record grid suggestions
   versus key scale separately: draft detection uses confirmed scale. Compare
   both wall strategies and auto selection, wall precision/recall/F1, portal
   matches/misses/extras and keyed lights. Separate existing probe failures
   from new ones. Mark missing probes, viewpoints or unscored layers as such.
4. Follow the guide's visual review for every case, including available fog
   previews. Apply `AGENTS.md` review routing. Inspect the input and key
   alongside both drafts for leaks, blocked passages, detached portals and
   hidden wall faces. Cite locations and distinguish key limitations from
   detector defects. If inspection is unavailable, mark review incomplete.

## Report

Write a fresh dated Markdown report in `.scratch/benchmark-evaluate/`. Record
revision and dirty state, scope, ingest report, reference, commands, exit codes
and local bundle paths. Append findings after each invocation. Keep exploratory
candidates separate from registered results and core, extra and generator
scores separate. Finish with every requested ID accounted for, coverage gaps,
regressions, visual findings and prioritized follow-ups. Return report path
and verdict; never promote a candidate or reference automatically.
