# 02: Glued portal ends

Spec: [Co-visible editor feedback](../spec.md) (#4 in [notes.md](../notes.md))

**What to build:** A portal end that rests on a wall's end point is glued to it. That's an open wall's first or last point, within the existing on-wall tolerance. Dragging a glued portal end drags every wall end point at that spot with it, on structural walls and object outlines alike, so a doorway between two walls never comes apart. Holding Alt while dragging lets go, and the end moves alone as today. Snapping applies to the dragged end as today, and the glued wall points follow the snapped position. Ends in the middle of a wall keep today's behaviour. The drag is one undo step and withdraws the walls and portals sign-offs.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Dragging a portal end resting on a wall end point moves that wall end point to the same place
- [x] Every wall end point at that spot follows, so walls meeting there stay joined
- [x] Works for structural walls and object outlines
- [x] Alt-dragging moves the portal end alone
- [x] A snapped drag puts the portal end and the glued wall points at the snap target
- [x] One undo restores the portal and the walls
- [x] The drag withdraws the walls and portals sign-offs
- [x] Ends on the middle of a wall behave as before
- [x] Browser e2e tests cover the above

## Comments

**2026-11-26:** Implemented in `55c0aa6`; `3b26f34` also verifies detector-created doorways and preserves other hosted portals when a glued drag moves their wall.
