# 09: Close circular walls at divider joins

**What to build:** A complete circular wall must block movement and sight all the way around, including where a straight divider meets it. Keep real doors and windows open for portals.

**Blocked by:** None (can start immediately).

**Status:** resolved

**Priority:** P0

- [x] Reproduce the sight leak from the review of `1bfd0f0` with a synthetic round tower, a divider and no exterior openings. The original draft leaves about 0.087 grid between the first and last points.
- [x] Verify the detected perimeter closes exactly through the angular wrap and shares points with the divider. A sight line through the former gap must hit the wall. Test a join at or near the wrap as well as one away from it.
- [x] Verify an uninterrupted ring without a divider still closes, and a ring with real openings retains the gaps and connected portal ends.
- [x] Compare both strategies and Auto before and after on all five core battlemats. Record wall precision, recall, F1, near-miss ends and matched/extra portals. Investigate any regression. Lake Tower keeps all five portals with no extras.
- [x] Have Astra inspect the rendered drafts against the battlemats and answer keys, and independently review the change before commit. A rounded F1 alone does not prove closure.

## Comments

The synthetic ring originally ended at 359 degrees. Complete rings now share
the divider's exact endpoints and wrap to the first junction. Sight tests
cover junctions at 0, 0.2 and 359.8 degrees and away from the wrap.
Astra verified Lake Tower's five openings and continuous perimeter.

### Core comparison for tickets 09-11

Against `1bfd0f0`. Single values were unchanged; arrows show before to after.
Auto still selects the marked strategy. Astra inspected both drafts against
each battlemat and answer key. No new visual defects were found.

| Map | Strategy | Precision | Recall | F1 | Near-miss ends | Matched/extra portals |
|---|---|---:|---:|---:|---:|---:|
| 01 | Floor boundary (Auto) | 1.000 | 0.999 | 1.000 | 7 | 11/0 |
| 01 | Paired edges | 0.378 | 0.077 | 0.128 | 34 | 10/0 |
| 02 | Floor boundary | 0.623 | 0.729 | 0.672 | 3 -> 2 | 3/0 |
| 02 | Paired edges (Auto) | 0.823 | 0.992 | 0.899 | 42 | 4/6 |
| 03 | Floor boundary (Auto) | 0.910 | 1.000 | 0.953 | 0 | 0/0 |
| 03 | Paired edges | 0.000 | 0.000 | 0.000 | 8 | 0/0 |
| 04 | Floor boundary | 0.009 | 0.008 | 0.008 | 14 -> 10 | 0/7 |
| 04 | Paired edges (Auto) | 1.000 | 0.858 | 0.923 | 0 | 5/0 |
| 05 | Floor boundary (Auto) | 0.744 | 0.754 | 0.749 | 0 | 0/0 |
| 05 | Paired edges | 0.801 | 0.611 | 0.693 | 72 | 0/9 |
