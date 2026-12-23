---
name: benchmark-ingest
description: Prepare verified battlemats and validate independent answer keys for local evaluation.
disable-model-invocation: true
---

# Benchmark Ingest

Work unattended. Use the requested candidates or, by default, all verified candidates
in rank order from the latest completed `.scratch/benchmark-scout/` report. If no
eligible input exists, report the missing prerequisite and stop.

Read `AGENTS.md`, `benchmark/manifest.md` and the `Case`, `CASES`, `_load_key`
and `_evaluate_case` definitions in `scripts/benchmark/runner.py`. Resolve the
main checkout's benchmark root as described in `docs/benchmark-validation.md`.

## Process each candidate

1. **Confirm provenance.** Check the original source, terms for private benchmark
   use, independent key authorship, map variant and floor. Compare against the
   manifest and earlier ingests. Reuse identical validated pairs by report
   reference. Record duplicates, uncertain rights or inaccessible inputs and move on.
2. **Isolate assets.** Reuse authorized scout files or fetch only the required
   public data. Use a fresh `benchmark\_candidates\<slug>\<run-id>\` under the
   main checkout. Verify destinations with `git check-ignore` before writing.
   Preserve originals; extract only needed regular data files inside that directory.
   Never execute downloaded code, upload assets or include art in reports.
3. **Pair image and key.** Select the unobstructed playable image matching the
   key. Prefer shipped UVTT/DD2VTT. For Foundry, convert a copy only when the
   scene's grid, offsets, floor and geometry map unambiguously to UVTT. Record
   transformations and omissions. The answer key comes from the source, never
   detector output. Block lossy or uncertain gameplay geometry.
4. **Validate geometry.** Decode the image and parse the key with `_load_key`.
   Check positive finite grid dimensions, consistent horizontal and vertical
   pixels per grid, finite coordinates, usable wall segments, distinct portal
   endpoints and light positions. Inspect raw data for silently dropped features.
   Different image resolutions are fine when grid extents and origin agree.
5. **Verify visually.** Overlay the parsed key on the selected image using
   `render_overlay` in `scripts/benchmark/render.py` with the runner's
   scale. Inspect the full extent and representative corners, openings and
   lights. Block unexplained shifts, crops, wrong floors or missing geometry.
   Record absent layers explicitly; no keyed lights means no light scoring.

## Handoff

Append one entry per candidate to a new dated `.scratch/benchmark-ingest/`
Markdown report. Resume an interrupted batch by rechecking file hashes. Keep
completed reports immutable. Record source and license links, scout reference,
variant, conversion notes, dimensions, grid scale, layer counts, visual evidence
and disposition (`ready`, `duplicate`, `blocked` with reason and next action).

For each **ready** pair include a unique `candidate-<slug>` ID, group (`extra`
or `generator`), benchmark-relative image and key paths, and both SHA-256 hashes.
These are inputs for `/benchmark-evaluate`, not permanent registrations.
Finish when every selected candidate is accounted for. Summarize counts and
report path. Leave the manifest, case registry, probes and existing assets intact.
