# 03: Wall detection and Walls review

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** Once the grid is confirmed, the `detect` call runs (with a spinner) and returns a draft of walls. The guided review opens on the Walls step (Walls → Portals → Lights; the later steps can be empty placeholders for now). Structural walls and object outlines are drawn over the battlemat as separate layers, and selecting a feature shows its UVTT attributes in a panel. The browser holds the draft; the backend stays stateless.

**Blocked by:** 01 (Launch the tool, open a battlemat, and type the grid size).

**Status:** resolved

- [ ] The `detect` call takes the battlemat, the confirmed pixels-per-grid, and an optional wall strategy, and returns structural walls, object outlines, the auto-picked wall strategy, and the strategy used
- [ ] The wall strategy is picked automatically: floor boundary when the border is a uniform void, paired edges otherwise (the 0.1–0.5 grid centreline). Both are ported from the bake-off branch
- [ ] Clean-up runs on detector output in this order: centrelines plus collinear and near-parallel merge plus half-grid snap; zero-length segments dropped and walls clipped to the map rectangle; segments that share an endpoint joined into polylines, split where three or more meet; each connected group classified (a bounding box of at most 2 grid on its longest side becomes an object outline, attached stubs stay structural)
- [ ] Nothing is dropped beyond zero-length segments
- [ ] Draft walls are polylines in grid units, each tagged as detector-made
- [ ] The guided review shows step navigation, the Walls step with both layers, and an attribute panel for the selected wall
- [ ] pytest (via the API, synthetic maps): void-bordered vs. other borders pick the right strategy; a forced strategy is honoured; snap, join at corners, split at junctions, object outline classification, attached stubs, zero-length drop, and clipping
- [ ] Playwright: confirm grid → spinner → Walls step shows both layers

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
