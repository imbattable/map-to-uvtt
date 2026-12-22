# 07: Detect and export portals

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** Detection now finds portals, and the structural walls are cut where each portal sits, so an open door actually opens in both importers. The Portals step of the guided review shows them on the canvas, with their attributes in the panel. Export writes them. A wall strategy switch also re-runs portal detection and cut-at-portals, replacing all portals.

**Blocked by:** 03 (Wall detection and Walls review), 04 (Export a walls-only UVTT file), 06 (Switch wall strategy).

**Status:** resolved

- [ ] Portal detection finds brown, door-sized bars whose two ends both touch a wall, plus gaps of about 1 cell between collinear walls (ported from the bake-off branch)
- [ ] Every detected portal starts as a door (`closed: true`) with position, two `bounds` endpoints, rotation (radians), and `freestanding`
- [ ] Clean-up step 5 runs after classifying: structural walls are cut at each portal, and the portal's bounds endpoints are snapped to the cut ends
- [ ] `detect` and wall re-detect both return portals; the strategy-switch confirmation also lists lost portal edits
- [ ] The Portals step shows portals as an overlay and shows their attributes when one is selected
- [ ] Export writes portals with 2-point bounds, clipped to the map rectangle; the summary counts doors and windows
- [ ] pytest: a synthetic door bar and a synthetic wall gap are both found; walls are cut and bounds snapped; re-detect replaces portals
- [ ] Playwright: the Portals step shows the detected portals, and the exported file contains them

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
