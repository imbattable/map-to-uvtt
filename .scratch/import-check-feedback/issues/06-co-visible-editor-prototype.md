# 06: Co-visible editor prototype

Spec: [Import-check feedback](../spec.md)

**What to build:** A throwaway single HTML page with a fake battlemat and a fake draft, for the GM to try the wave-2 editor before it's built for real. HITL: the GM uses it and decides. It covers:

- walls, object outlines, and portals always visible, with a lights toggle
- a single toolbar with V/W/P/L/Esc shortcuts
- an inventory with groups Walls (Structural, Object outlines), Portals, and Lights; click selects and pans, hover highlights, a visibility toggle per group, sign-off in the group headers
- click selection across categories by priority (point > portal > wall line > object outline > light), with Tab cycling
- wall drawing with a rubber-band preview, snapping (toggle, Alt bypass), hints, and Backspace
- portal placement on a wall with cut/heal, comparing gesture (a), two clicks on a wall, against (c), one click places a one-grid portal and its ends are then dragged

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] The prototype lives next to the spec in this folder and needs no backend (captured on branch `prototype/co-visible-editor`, see Prototype below)
- [x] The GM has tried every item above
- [x] The chosen portal gesture is recorded in a comment on this ticket
- [x] Any change to the wave-2 decisions in the spec is recorded here and the affected tickets (07–12) are updated
- [x] Decide whether to write the deferred ADR "one co-visible editor replaces the per-category review steps": written as [ADR 0002](../../../docs/adr/0002-one-co-visible-editor.md)

## Answer

**Question:** does one co-visible editor feel right to the GM? It has a single toolbar, an inventory, priority click selection with Tab, responsive wall drawing, and portals that cut walls. And which portal gesture is better?

**Verdict:** yes. The layout is clean with no coordinate clutter, and inventory hover highlighting is especially useful. Portal gesture **(a)**, two clicks on a wall, is chosen over (c). Changes the GM asked for, now folded into the [spec](../spec.md):

- **Selection popup:** a popup beside a selected light (range, intensity, colour, shadows) or portal (door/window, its wall or freestanding, width) replaces the attribute panels. A form in the inventory was tried and rejected. → ticket 07, and ticket 12 loses its field-removal work.
- **Alt lets go of walls:** holding Alt on either click of gesture (a), or while dragging a portal end, releases the wall. A portal is on a wall exactly when both ends lie on the same structural wall; otherwise it's freestanding. → ticket 09.
- **Snapping to sections:** snapping goes to wall/outline sections when no point is in range, with a square marker. Alt bypasses all snapping. → ticket 10.

The prototype also showed these, and the GM didn't object:
- A portal cut or heal also withdraws the walls sign-off.
- Undo restores sign-offs too.
- Deleting a wall leaves its portals freestanding.
- A portal end dragged past a corner cuts round the corner.

Tickets 08 and 11 are unchanged.

## Prototype

`PROTOTYPE-co-visible-editor.html` is a single file opened by double-click, with free play and 7 guided walkthroughs. Its reducer is the `Editor` module in the first `<script>` section. The source is captured on the `prototype/co-visible-editor` branch and isn't on main. To open it, run `git switch prototype/co-visible-editor` and double-click the file.

## Comments

**2026-11-22:** The first `/implement-spec` run built an earlier prototype at `.scratch/import-check-feedback/prototype/co-visible-editor.html` on the integration branch. The prototype the GM actually used, on branch `prototype/co-visible-editor`, superseded it, and the earlier one was deleted when main was merged into `import-check-feedback`.

**2026-11-23, GM, first pass:** Layout looks very good and clean, with no clutter from too many coordinates. Highlighting from the inventory is especially liked, and the inventory is very useful overall. Missing: a way to set light parameters (range, colour, etc.) when a light is selected, in the inventory or as a popup next to the light. Both placements were added to the prototype (toolbar switch "Light settings", walkthrough "Light settings") for comparison. Their outcome may add a light-settings decision to the wave-2 spec and ticket 07 or 08.

**2026-11-23, GM, second pass:**
- **Decided:** a popup next to the selected feature, not a form in the inventory. Portals get a popup too, to switch between door and window. Prototype updated, and the inventory variant was removed.
- **Found:** the portal tool stuck to walls, so a freestanding portal could only be started off a wall. Now holding Alt lets go of the wall for either click in (a), for the placement click in (c), and while dragging a hosted end. A portal sits on a wall only when both ends lie on the same wall; otherwise it's freestanding and the wall heals.
- **Found:** snapping should also catch wall sections, not just points. Now snapping goes to corners and portal ends first, then to the nearest point on any wall or outline section within the snap radius, shown by a square marker. Alt bypasses both.
- **To fold into the spec when wave 2 is finalised:** the selection popup (light settings, portal type), Alt releasing wall-sticking, snapping to sections, and the both-ends-on-one-wall rule for portals. Affects tickets 07, 09, 10, 12.

**2026-11-23, GM, final:** Portal gesture (a), two clicks on a wall, is preferred over (c). Prototype done. Decisions folded into the spec and tickets 07, 09, 10, and 12; ADR 0002 written; ticket resolved.
