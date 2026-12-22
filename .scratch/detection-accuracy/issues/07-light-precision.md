# 07: Reject decorative highlights without losing real lights

**What to build:** The GM sees fewer false lights on decorations while retaining real flames across pixel-art and painted battlemats.

**Blocked by:** 01: Freeze reviewed baselines

**Status:** resolved

- [x] Start with failing synthetic examples of decorative highlights near real lights. Use general visual evidence, not map-specific locations.
- [x] At the existing one-grid positional tolerance, require at least 3 matches and at most 1 extra on every Guard Room export. Require at least 11 matches and at most 5 extras on every Bone Crypt export, including core.
- [x] Require at least 31 matches and at most 1 extra on Izudin ground; keep the basement at 7 matches and zero extras. Apply limits to each export, not averages or successive iterations.
- [x] Check light counts explicitly against the frozen baseline. Allow no lost matches or additional extras on other scored core cases. Mark maps with no keyed lights unscored.
- [x] Inspect shelves, banners, coffin crosses and flames against the input and key. Record before/after evidence, recheck integrated earlier gates and stop for review if a hard target remains unmet.

## Comments

Independent pass on `8006375`. Local evidence: `benchmark\da-20261220\da07-white\`
(`light-gates.txt`, `summary.md`, full reports and renders). All 19 comparisons
passed. One-grid matches/extras vs reference:

- Guard 4/6 → 4/0 on both 128 and 140 variants; 4/1 at 16 (banner remains).
- Bone 12/22 → 12/0 on all six exports including core. Shelves and coffin
  crosses rejected; flames retained.
- Izudin ground 32/4 → 32/0; basement unchanged 7/0.
- Sixth Facet 6/0 and Lake Tower 0/0 unchanged. Core 01, 03 and both Cinder
  exports unscored.

Review caught white centres removing neighbourhood support. Added failing
examples for both flame sizes beside white decoration; all 19 light tests
now pass. Geometry and scores identical to `da07-cores`. Non-light results
unchanged from reference: grid 3/12, exact Auto portals 9/19, 131 existing
probe failures across tracks. Those earlier gates remain open.
