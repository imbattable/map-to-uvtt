# 07: Co-visible editor, single toolbar, and selection

Spec: [Import-check feedback](../spec.md)

**What to build:** Walls, object outlines, and portals are always drawn together while editing, and lights can be toggled. The review steps no longer decide what's drawn or which tools are offered: one toolbar holds select, draw wall, draw portal, place light, split, and delete, with V/W/P/L/Esc shortcuts. A click selects the nearest feature of any category by priority, and Tab cycles overlapping candidates. Selecting a light or portal opens a popup beside it (settled on ticket 06), replacing the per-category attribute panels. Sign-off stays per feature category and export gating is unchanged. See [ADR 0002](../../../docs/adr/0002-one-co-visible-editor.md) and the prototype on branch `prototype/co-visible-editor`.

**Blocked by:** 06 (Co-visible editor prototype).

**Status:** resolved

- [x] Walls, object outlines, and portals are drawn at the same time, whatever the current sign-off state
- [x] Lights have a show/hide toggle
- [x] One toolbar offers every tool; V, W, P, L, and Esc switch tools
- [x] A click picks the nearest feature within a screen-space radius, by priority point > portal > wall line > object outline > light
- [x] Tab cycles the candidates under the cursor
- [x] A selected light shows a popup beside it with range, intensity, colour, and shadows
- [x] A selected portal shows a popup beside it, clear of its ends, that switches door/window and shows its wall (or "freestanding") and width
- [x] The popup has Delete and close (×/Esc), hides while dragging or mid-gesture, and follows pan and zoom
- [x] Each popup change is one undo step and withdraws that category's sign-off
- [x] The per-category attribute panels and their coordinate and rotation fields are gone; positions and portal ends are edited by dragging
- [x] Per-category sign-off and export gating behave as before
- [x] Browser e2e tests cover co-visibility, the shortcuts, selection priority, Tab cycling, and the light and portal popups

## Comments

**2026-11-23:** Built on `ticket/07`. The review steps and attribute panels are gone; `#review` is now a plain parked container (wall strategy, outlines-as-walls, ambient, `#signoff-walls|portals|lights` with `data-signed`) for ticket 08 to restructure into inventory headers.
- **Seams for 08:** one `selection` ref (`{kind: "wall", layer, wall, point}`, `{kind: "portal", portal, end}`, `{kind: "light", light}`; `syncSelection()`/`select()`) and one `visible = {structural, outlines, portals, lights}` object. Only `lights` is toggled (toolbar `#show-lights`); `candidatesAt` in `pick.js` already honours all four flags.
- **Test seams:** canvas `data-tool` (select/wall/portal/light/split) and `data-selected` (structural, structural-point, outline, outline-point, portal, portal-end, light, or empty); `#popup` with `#popup-close`, `#light-*`, `#portal-door|window|host|width|delete`. Wall coordinates are read from the autosave in tests (`saved_walls`).
- **Behaviour choices:** portal and light tools place one feature, then return to Select. Points and portal ends are pickable on any wall and dragged directly; wall lines and empty ground pan. Tab cycles only while the cursor is over the canvas. Undo no longer jumps steps; it flashes `#review[data-highlight]` and reselects the changed feature. The popup's "Sits" shows `on Wall N` or `freestanding` from the portal's stored `freestanding` flag; ticket 09 replaces that with the derived rule.
- **Not done here:** portal ends still don't snap or cut walls (09), and the inventory and header sign-off are 08.
