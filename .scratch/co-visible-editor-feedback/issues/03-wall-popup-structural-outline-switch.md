# 03: Wall popup with a Structural / Object outline switch

Spec: [Co-visible editor feedback](../spec.md) (#6 in [notes.md](../notes.md))

**What to build:** Selecting a structural wall or an object outline (the line, not a single point) opens a popup beside it, placed like the portal popup. It has a Structural / Object outline switch, the line's point count, Delete, and close (×/Esc). Switching moves the line to the other layer, as one undo step, and withdraws the walls sign-off. Portals on a structural wall that becomes an outline turn freestanding, by the existing on-a-wall rule. An object outline is drawn by drawing a wall and switching it, so there's no new tool. The toolbar's "Make structural" button goes.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Selecting a structural wall or an object outline line opens the popup. Selecting a single point doesn't
- [x] The switch turns a structural wall into an object outline and back, and the inventory and canvas follow
- [x] Each switch is one undo step and withdraws the walls sign-off
- [x] Portals on a wall switched to an outline become freestanding, and they're hosted again when it's switched back
- [x] The popup shows the point count, and Delete and ×/Esc work as in the other popups
- [x] There's no "Make structural" button in the toolbar
- [x] Browser e2e tests cover the above

## Comments

**2026-11-26:** Implemented in `77fdb36`; `3b26f34` keeps the popup beside visible wall geometry and preserves signed geometry and portal hosting across reloads.
