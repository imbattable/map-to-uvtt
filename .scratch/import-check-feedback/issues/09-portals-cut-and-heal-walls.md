# 09: Portals cut and heal walls

Spec: [Import-check feedback](../spec.md)

**What to build:** Portals are placed by hand with gesture (a), chosen on ticket 06: the first click on a wall marks one end, and the second end slides along that same wall. Holding Alt on either click lets go of the wall. A portal whose two ends lie on the same structural wall cuts that wall between its ends, as detection already does. Otherwise it's freestanding, and the freestanding flag follows from that rule. Deleting the portal heals the gap, and dragging an end along the wall re-cuts it. Alt-dragging an end pulls it off the wall: the portal becomes freestanding and the wall heals. Dragging it back onto the wall attaches it again. Walls and portals never drift out of sync. The prototype (branch `prototype/co-visible-editor`) stored walls whole and derived cuts from portal ends; consider the same.

**Blocked by:** 07 (Co-visible editor, single toolbar, and selection).

**Status:** resolved

- [x] Two clicks on a wall place a portal whose second end slides along that wall, and the wall is cut between the ends
- [x] Holding Alt on either click lets go of the wall, so a freestanding portal can start on a wall
- [x] Deleting the portal heals the wall
- [x] Dragging a portal end along its wall re-cuts the wall
- [x] Alt-dragging an end off the wall frees the portal and heals the wall; dragging it back onto the wall attaches it again
- [x] A portal is freestanding exactly when its two ends don't lie on the same structural wall
- [x] Each portal edit and its cut/heal are one undo step, and a cut or heal withdraws the walls sign-off
- [x] Browser e2e tests cover place-cut, Alt placement, delete-heal, move-recut, Alt-drag detach, and undo

## Comments

2026-11-23: Walls stored whole; cuts derived from portal ends (`portal_wall.js`: `hostOf`, `cutWalls`, `endPoint`, `joinAtPortals`). Detected pre-cut pieces are re-joined at portals on detection/strategy switch. Freestanding derived; export sends cut walls. Portal edits touching a wall clear walls + portals sign-off. Snapping left to ticket 10.
