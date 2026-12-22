# 10: Preserve thin partitions through floor detection

**What to build:** Rooms separated by a thin drawn wall must stay separate in the Floor boundary draft. Reveal 0.1 grid beyond the floor where possible; when the two offsets would overlap, keep the partition at its centre.

**Blocked by:** None (can start immediately).

**Status:** resolved

**Priority:** P1

- [x] Reproduce the missing 10-pixel divider at 70 pixels per grid from the review of `1bfd0f0`. Start with a synthetic battlemat and exercise the production detection path, not a prepared floor mask.
- [x] Verify horizontal and vertical dividers survive floor detection and cleanup. Check the final structural wall joins both ends and blocks a crossing between the rooms, without duplicate parallel walls.
- [x] Verify an intentional doorway stays clear and an ordinary exterior wall retains its 0.1-grid reveal within raster precision.
- [x] Compare both strategies and Auto before and after on all five core battlemats. Record wall precision, recall, F1, near-miss ends and matched/extra portals. Investigate any regression. Check Weeping Crypt's narrow connections, Hollow Deeps' contours and Bone Crypt's visible upright faces.
- [x] Have Astra inspect the rendered drafts against the battlemats and answer keys, and independently review the change before commit.

## Comments

Recover straight thin partitions separately from the perimeter on uniform
void backgrounds. This avoided three false portals on 02's manual Floor
boundary draft. Astra's review exposed gaps in a shifted room and at a
T-junction, and false walls on printed grids. Regression tests reproduce
all three; Astra verified the corrections and the [core comparison](09-close-circular-walls-at-divider-joins.md#core-comparison-for-tickets-09-11).

Post-commit review exposed a missing middle section between two doors and
three parallel partitions mistaken for a grid. Retain supported collinear
sections and require crossing grid evidence. Astra verified both fixes,
including offset printed grids in both orientations.
