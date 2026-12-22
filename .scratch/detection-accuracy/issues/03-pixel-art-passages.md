# 03: Distinguish doors from open pixel-art passages

**What to build:** A GM can open and close a visible pixel-art door without having to remove invented portals from nearby passages.

**Blocked by:** 01: Freeze reviewed baselines

**Status:** resolved

- [x] Start with failing synthetic tests distinguishing a door from an open gap in upright masonry, including scale and drawn-grid variations.
- [x] On each Guard Room export, Auto matches only the east door. Confirm attachment and closed/open operation on the reviewed crossing; no structural wall spans the open doorway.
- [x] Auto emits no portals on any Bone Crypt export, including core. Protect the four side passages, adjacent sight lines and painted wall visibility.
- [x] Check both layouts at 16 px manually confirmed and at 128 and 140 px with and without grids. Use general evidence, not layout-specific rules.
- [x] Compare both strategies and Auto against the frozen references under the spec's regression rules. Record measurements and visual findings, distinguishing wall-face offsets from gameplay defects.

## Comments

After review fixes, `benchmark\da-20261220\da03-reviewed\summary.md` and
per-case reports show 19/19 comparisons passed against `reference`, no new
failures and 99/99 Auto probes passed on these two layouts. Guard Room Auto
matched only the east door on all five exports. Its centre is half a grid
above the keyed base, on the painted panel. Both jambs attach; the reviewed
crossing blocks closed and clears open. Bone Crypt Auto kept all four side
passages open and emitted no portals on all six exports including core.
Floor boundary reveals the upright bricks; unchanged paired edges still
cast furniture shadows. All renders match the local `da03-jambs` review.
Synthetic tests also reject separate wooden posts, solid timber and furniture
inside either floor edge. 82 targeted tests passed.
