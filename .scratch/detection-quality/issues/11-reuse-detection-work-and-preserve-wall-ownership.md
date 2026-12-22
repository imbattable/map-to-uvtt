# 11: Reuse detection work and preserve wall ownership

**What to build:** Produce the same wall and portal drafts without repeating image preparation or strategy selection. Keep each segment paired with its wall so changes in traversal order cannot turn a solid object into a doorway.

**Blocked by:** None (can start immediately).

**Status:** resolved

**Priority:** P2

- [x] Select the automatic wall strategy once per draft, including fallback paths. A manual choice still reports both the automatic choice and the strategy used.
- [x] Reuse the prepared image and gradients shared by curved wall detection and tracing. Demonstrate the redundant work is gone with a before/after trace on Lake Tower and a fallback case.
- [x] Carry segment ownership through portal detection without relying on a second traversal in the same order. Verify reordering independent walls preserves genuine doorway gaps and rejects false portals across opposite faces of a closed pillar.
- [x] Compare the same inputs immediately before and after this refactor for both strategies and Auto on all five core battlemats. Verify equivalent structural walls, object outlines, portal bounds and hosts, not just equal rounded scores.
- [x] Have Astra inspect the rendered drafts against the battlemats and answer keys, and independently review the change before commit.

## Comments

Profiling Auto on Lake Tower showed strategy selections falling from two to
one and Sobel calls from six to four. On Sixth Facet's fallback, selections
fell from two to one and Sobel calls stayed at two. All 15 drafts (Auto and
both manual choices on five maps) matched the pre-refactor geometry exactly.
Astra reviewed the code and [core comparison](09-close-circular-walls-at-divider-joins.md#core-comparison-for-tickets-09-11).
