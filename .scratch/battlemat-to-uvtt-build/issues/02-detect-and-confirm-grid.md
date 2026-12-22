# 02: Detect and confirm the grid

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** After opening a battlemat, the GM lands on a mandatory grid confirmation step. The detected grid is drawn over the battlemat. The GM sees the top size and up to three runner-up sizes, can click one to preview it, or can type a size. No other detection runs until the GM confirms the grid.

**Blocked by:** 01 (Launch the tool, open a battlemat, and type the grid size).

**Status:** resolved

- [ ] Grid detection scores every square size that tiles the image exactly by the periodicity of its edge projections, and picks the smallest near-best size of at least 50 px (start from the classical detector on the `prototype/detection-bake-off` branch)
- [ ] The API returns the top size plus up to 3 runner-up sizes, with no confidence score
- [ ] Clicking a runner-up previews it on the overlay; the free-entry field still works
- [ ] A typed size that doesn't tile the image is accepted, with a warning that importers will stretch the map slightly
- [ ] The grid step shows a reminder that hex maps need the hex grid type set in the VTT after import
- [ ] Nothing else is detected until the GM confirms the grid
- [ ] pytest: synthetic gridded and gridless images that tile exactly return the right top size and sensible runner-up sizes
- [ ] Playwright: open → choose a runner-up → confirm, and open → type a size that doesn't tile → see the warning

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
