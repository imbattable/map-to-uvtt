# 16: Smoke & Spectre import checklist and first run

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** A recorded manual checklist in the repo for checking that exports import correctly into Owlbear Rodeo's Smoke & Spectre! extension, plus a first dated run on the five core benchmark maps. HITL: the GM does the imports in Owlbear Rodeo.

**Blocked by:** 08 (Edit portals), 11 (Export target, feet per square, and ambient), 12 (Sign-off and export gating).

**Status:** resolved

- [ ] A checklist doc in the repo describes the procedure: export each of the five core benchmark maps for Smoke & Spectre, import through Smoke's "Scene" path, then check image/grid alignment, walls blocking, doors, windows arriving as open doors, and the 40 ft radius of the default light
- [ ] The doc says to re-run it when export code changes and before a release, and to append one dated results line per run
- [ ] The first run is recorded for all five core maps
- [ ] Any failure found is filed as a new ticket in this folder

## Comments

- 2026-11-21: Resolved. Checklist in `docs/smoke-import-check.md`; first run by aesswein on `29a0b3d`, all five core maps PASS, no failures to file. Session feedback is tracked separately as new work.
