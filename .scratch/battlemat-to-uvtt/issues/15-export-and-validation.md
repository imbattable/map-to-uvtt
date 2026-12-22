# Export and validation workflow

Type: grilling
Status: resolved
Blocked by: 13

## Question

How is an exported UVTT file checked against Smoke & Spectre, both during development and by the GM? How is the GM told what still needs fixing after import? [How Smoke & Spectre imports UVTT](08-smoke-and-spectre-import.md) gives a "Compatible with both" checklist and some known gaps: Smoke never imports windows, reads light range as feet, and stretches the image to `map_size × pixels_per_grid`. [Tech stack](07-tech-stack.md) has Python build the export and test with pytest and Playwright.

Decide:

- which checklist items the export enforces automatically (for example `ffRRGGBB` colours, embedded PNG/WebP, grid units), and which are covered by tests;
- how Smoke & Spectre import is validated during development: manual import of benchmark exports, a recorded checklist, or anything automatable;
- what the GM sees at export time about post-import fixes (for example windows, which Smoke never imports), and in what form (an export dialog, a note, or nothing). [Light defaults](13-light-defaults.md) adds a per-draft export target (Smoke & Spectre by default, or Foundry) that sets the light range unit, so range no longer needs a fix after import. Decide whether the export target changes anything else in the file or in this message, and how the Foundry target is checked, given that Foundry isn't tested;
- the export file name and the download mechanism.

## Comments

**2026-11-20, grilling round 1 (asked, unanswered: the GM was unavailable).** These are recommendations only, not decisions. Restart the grilling with the GM from here.

Facts: Smoke's file picker accepts `.dd2vtt,.ddvtt,.uvtt,.fvtt,.json` and rejects a file unless `walls`, `line_of_sight` or `objects_line_of_sight` is non-empty. Foundry's picker accepts `.dd2vtt`, `.df2vtt`, `.uvtt`. `map_size` may be a float, and Foundry drops features outside the map rectangle.

1. **One export validator.** Recommended: a single Python checklist function, run on every export and reused by pytest. It auto-fixes format 0.3, origin 0,0, integer ppg, `map_size = image px / ppg`, writes every array (incl. `objects_line_of_sight: []`), writes `ffRRGGBB` colours and 2-point bounds, clips features to the map rectangle, and writes range in the export target's unit (integer for Smoke). It blocks export only when there are no walls (Smoke would reject the file).
2. **Image and size limits.** Recommended: embed PNG/WebP byte-for-byte; re-encode JPEG to WebP q90. Going over 25 MB, 67 MP, or 11,000 px per edge only warns and never blocks.
3. **Tests.** Recommended: pytest asserts each checklist item on synthetic drafts (range 40 for Smoke and 8 for Foundry for the default flame, image handling, no-walls block). Playwright covers export through to download. No golden whole-file snapshot.
4. **Smoke validation during development.** Recommended: manual, with a recorded checklist in the repo (e.g. `docs/smoke-import-check.md`). Import the five core benchmark exports through Smoke's "Scene" path, check image/grid alignment, walls, doors, windows-as-open-doors, and the 40 ft light radius, and append a dated results line per run. Re-run it when export code changes and before a release.
5. **What the GM sees.** Recommended: a pre-download export summary dialog with feature counts, validator warnings, and target-specific after-import notes (Smoke: "N windows import as open doors; use *Enable Window*"; both: hex grid reminder when relevant, ambient not read). The notes appear only in the dialog, never in the file.
6. **Export target scope.** Recommended: the target changes only the range unit and the dialog notes. For Foundry the dialog says "Foundry import is untested." Foundry is checked only by pytest and format compliance.
7. **File name and download.** Recommended: a browser download (Blob + `<a download>`) of the `export` response, named `<battlemat stem>-<target>.uvtt` (e.g. `crypt-smoke.uvtt`). The server writes no files.

**2026-11-20, grilling rounds 1 and 2 with the GM.** The GM accepted all round 1 recommendations above, answered round 2 (hex reminder, auto-fix reporting, target toggle, post-export state), and confirmed the summary below.

## Answer

- **Export validator.** One Python checklist function runs on every export, and pytest reuses it.
  - It auto-fixes: `format` 0.3, origin 0,0, integer `pixels_per_grid`, and `map_size = image px / ppg`. It writes every array (including `objects_line_of_sight: []`), `ffRRGGBB` colours, and 2-point portal bounds. It clips features to the map rectangle and writes light range in the export target's unit (an integer for Smoke).
  - It blocks export only when both wall arrays are empty, because Smoke rejects that file.
- **Image.** PNG and WebP are embedded byte-for-byte; JPEG is re-encoded to WebP q90 (Foundry mislabels Exif JPEG). Over 25 MB, 67 MP, or 11,000 px per edge gives a warning, never a block.
- **Tests.** pytest asserts each checklist item on synthetic drafts: range 40 (Smoke) / 8 (Foundry) for the default flame, image handling, the no-walls block. Playwright covers export through to the downloaded file. No golden whole-file snapshot.
- **Smoke & Spectre validation during development.** Manual, with a recorded checklist in the repo (e.g. `docs/smoke-import-check.md`). Import the five core benchmark exports through Smoke's "Scene" path, then check image/grid alignment, walls blocking, doors, windows arriving as open doors, and the 40 ft light radius. Append a dated results line per run. Re-run when export code changes and before a release. Not automated.
- **Export summary dialog** shown before the download. It contains:
  - counts of walls, object outlines, doors, windows, and lights;
  - validator warnings (size limits);
  - only the auto-fixes that change geometry or values, with counts (e.g. features clipped to the map edge, ranges rounded to whole feet). Format-level fixes stay silent;
  - after-import notes for the current target. Smoke: "N windows will import as open doors; use *Enable Window*." Both: ambient isn't read. Foundry: "Foundry import is untested."
  - The hex reminder is not shown here; it stays at the grid step, since the tool can't tell a hex map.
  - Notes appear only in the dialog, never in the file. The GM confirms to download.
- **Export target.** It changes only the light range unit and the dialog notes. The dialog has a target toggle; switching converts ranges losslessly and keeps the Lights sign-off, and the notes and file name update. Foundry is checked only by pytest and format compliance.
- **File name and download.** The browser downloads the `export` response (Blob + `<a download>`) as `<battlemat stem>-<target>.uvtt`, e.g. `crypt-smoke.uvtt`, `crypt-foundry.uvtt`. The server writes no files.
- **After export.** Nothing resets: draft, sign-offs, and undo history stay. The GM can re-export or keep editing; an edit clears that category's sign-off as usual.
