# 04: Export a walls-only UVTT file

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** The GM can export the current draft. The browser sends the battlemat, the draft, and the settings to the `export` call. One Python validator auto-fixes the cross-importer checklist and builds the UVTT file with the image embedded. A summary dialog shows before the download, and the browser downloads the file as `<battlemat stem>-smoke.uvtt`. Export gating on sign-off comes later (12), so for now export is always available. Portals and lights are written as empty arrays until 07 and 09 add them.

**Blocked by:** 03 (Wall detection and Walls review).

**Status:** resolved

- [ ] One validator function runs on every export and is reusable from tests
- [ ] It writes `format` 0.3, `map_origin` 0,0, integer `pixels_per_grid`, and `map_size` = image px / ppg (may be a float)
- [ ] It writes every array, including `objects_line_of_sight: []`, `portals`, and `lights`
- [ ] It clips features to the map rectangle and writes `environment` with the defaults (`baked_lighting: true`, `ambient_light: "ffffffff"`)
- [ ] Object outlines go to `objects_line_of_sight`
- [ ] PNG and WebP are embedded byte-for-byte; JPEG is re-encoded to WebP q90
- [ ] Over 25 MB, 67 MP, or 11,000 px per edge gives a warning and never blocks
- [ ] Export is blocked, with a clear reason, only when both `line_of_sight` and `objects_line_of_sight` would be empty
- [ ] The response carries the file plus a summary report: counts of walls, object outlines, doors, windows, and lights; warnings; and value-changing fixes with counts (e.g. features clipped). Format-level fixes are silent
- [ ] The summary dialog shows the report and the ambient-not-read note; the GM confirms to download
- [ ] The download uses a Blob and `<a download>`, named `<stem>-smoke.uvtt`; the server writes no files; nothing resets after export
- [ ] pytest asserts each checklist item on its own (no golden whole-file snapshot), the image handling, size warnings, and the no-walls block
- [ ] Playwright: detect → export → the dialog shows counts → the downloaded file has the right name and parses as UVTT

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
