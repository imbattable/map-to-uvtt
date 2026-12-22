# Spec: Import-check feedback

Status: ready-for-agent

Source: [notes.md](./notes.md), the GM's feedback from the first smoke import check ([ticket 16](../battlemat-to-uvtt-build/issues/16-smoke-import-checklist-first-run.md)), sharpened in a grilling session. Vocabulary follows [GLOSSARY.md](../../GLOSSARY.md). Respects [ADR 0001: Python backend for detection](../../docs/adr/0001-python-backend-for-detection.md). Note numbers below (`#n`) refer to the items in notes.md.

## Problem Statement

The first real use of the tool, preparing the five core benchmark battlemats for import into Smoke & Spectre, showed that the draft imports fine but correcting it is painful. The review shows one feature category at a time, so the GM can't see how walls, object outlines, and portals fit together. Walls even look broken when the portals that fill their gaps are hidden. Portals and walls are separate things in the editor: a portal added by hand doesn't cut the wall it sits on, so doorways aren't seamless. Drawing walls feels unresponsive: there are no hints for the current step, no snapping, no way to remove a single point, and Ctrl-Z undoes the edit made *before* the wall being drawn instead of its last point. There's no readout of cursor coordinates. When none of the grid guesses is right (04 Lake Tower should be 100), the manual pixels-per-grid field is easy to miss because it sits in the header, away from the grid step. With the Floor boundary strategy, walls sit on the floor edge, and on curvy maps like 03 The Hollow Deeps they cross onto the floor in places, so fog of war leaks a few pixels into rooms. Editing a portal's rotation does nothing visible.

## Solution

Fix the friction in two waves.

**Wave 1, in the current editor (no layout change):** an "Other" option in the grid step for typing a whole-number pixels-per-grid, undo while drawing that removes the last point, single-point delete, a cursor coordinate readout, and Floor boundary walls kept just inside the drawn wall so they never lie on the floor.

**Wave 2, after a throwaway prototype settles the new layout and gestures:** one editor where walls, object outlines, and portals are always visible together (lights can be toggled), with a single toolbar and keyboard shortcuts in place of the per-category review steps. A collapsible inventory lists every feature by category, supports selection, and carries each category's sign-off. Portals placed on a wall cut it, and the wall heals when the portal is removed. Snapping, a rubber-band preview, and step-by-step hints make drawing responsive. Portal rotation is handled last, once the new portal workflow is known.

## User Stories

### Grid

1. As a GM, I want an "Other" choice in the grid step next to the detected size and runner-ups, so that I can enter the right size when every guess is wrong.
2. As a GM, I want the "Other" field to take a whole number of pixels per grid, so that it matches the grid sizes UVTT stores.
3. As a GM, I want a typed size to preview and confirm exactly like a picked guess, so that I don't have to learn a second flow.
4. As a GM, I want the not-tiling warning to apply to a typed size too, so that I know if importers will stretch the map.

### Drawing walls (wave 1)

5. As a GM, I want Backspace to remove the last point of the wall I'm drawing, so that I can fix a misclick without restarting the wall.
6. As a GM, I want Ctrl-Z to remove the last point of the wall I'm drawing too, so that undo does what I expect mid-wall.
7. As a GM, I want Ctrl-Z to stop changing my earlier, committed edits while a wall is in progress, so that I don't lose work by accident.
8. As a GM, I want Esc to cancel the wall I'm drawing, so that I can drop it in one step.
9. As a GM, I want Ctrl-Z to return to normal undo once the wall in progress is empty or cancelled, so that history stays predictable.
10. As a GM, I want finishing a wall to be one undoable step, so that one Ctrl-Z after finishing removes the whole new wall.

### Editing points (wave 1)

11. As a GM, I want to select one point of a wall and delete it, so that I can remove a bad corner without redrawing the wall.
12. As a GM, I want deleting a middle point to join its two neighbours, so that the wall stays connected.
13. As a GM, I want deleting an end point to shorten the wall, so that I can trim overshoots.
14. As a GM, I want a wall left with fewer than two points to disappear, so that no invisible stubs end up in the export.
15. As a GM, I want point delete to work on object outlines too, so that both kinds of line edit the same way.
16. As a GM, I want point delete to be undoable, so that a wrong delete costs one Ctrl-Z.

### Coordinates (wave 1)

17. As a GM, I want to see the cursor position in battlemat pixels, so that I can place and check points precisely.
18. As a GM, I want to see which grid cell the cursor is over, so that I can line things up with the grid.
19. As a GM, I want the readout to stay correct at any zoom and pan, so that I can trust it.

### Floor boundary placement (wave 1)

20. As a GM, I want Floor boundary walls to sit just inside the drawn wall, so that fog of war doesn't leak a few pixels into rooms.
21. As a GM, I want Floor boundary walls never to cross onto the floor, even on curvy maps, so that vision stops where the drawn wall starts.
22. As a GM, I want the inset to scale with the grid, so that it looks the same on high- and low-resolution battlemats.
23. As a GM, I want the change not to make detection worse on maps where it already works (01–03), so that the fix costs nothing.

### Prototype (wave 2 prerequisite)

24. As the GM and developer, I want a throwaway prototype of the co-visible editor with fake data, so that I can try the layout and gestures before the real editor is rebuilt.
25. As the GM, I want the prototype to compare two portal placement gestures, so that I pick the one that feels right by using both.

### Co-visible editor (wave 2)

26. As a GM, I want walls, object outlines, and portals always shown together while editing, so that I see how they fit and gaps aren't mistaken for broken walls.
27. As a GM, I want to toggle lights on and off, so that their range circles don't clutter wall editing.
28. As a GM, I want one toolbar with select, draw wall, draw portal, place light, split, and delete, so that I don't switch review steps to reach a tool.
29. As a GM, I want keyboard shortcuts (V select, W wall, P portal, L light, Esc back to select), so that I can switch tools without the mouse.
30. As a GM, I want one click to select the nearest feature of any category, so that I can edit whatever I see.
31. As a GM, I want clicks to prefer points over portals over wall lines over object outlines over lights, so that a precise click hits the precise thing.
32. As a GM, I want Tab to cycle through overlapping candidates under the cursor, so that I can reach a feature hidden under another.
33. As a GM, I want sign-off to stay per feature category (walls, portals, lights), so that export gating works as before.
53. As a GM, I want a popup next to a selected light with its range, intensity, colour, and shadows, so that I edit it where I'm looking.
54. As a GM, I want a popup next to a selected portal that switches it between door and window, so that changing its type takes one click.

### Inventory (wave 2)

34. As a GM, I want a collapsible inventory listing every feature by category (Walls with Structural and Object outlines, Portals, Lights), so that I get an overview like in CAD tools.
35. As a GM, I want clicking an inventory item to select it and pan it into view, so that I can find small or hidden features.
36. As a GM, I want hovering an inventory item to highlight it on the canvas, so that I can tell items apart.
37. As a GM, I want a visibility toggle per inventory group, so that I can hide what I'm not working on when I want to.
38. As a GM, I want each category's sign-off in its inventory header, so that review and approval live in one place.
39. As a GM, I want object outlines to stay under the walls sign-off, so that the feature categories don't change.

### Portals on walls (wave 2)

40. As a GM, I want placing a portal on a wall to cut that wall under the portal, so that doors and windows are seamless.
41. As a GM, I want deleting a portal to heal the wall gap, so that removing a door doesn't leave a hole.
42. As a GM, I want moving a portal end along its wall to re-cut the wall, so that resizing a door keeps the wall seamless.
43. As a GM, I want a portal placed away from any wall to be freestanding, so that loose doors still work.
44. As a GM, I want portal cuts and heals to undo in one step with the portal edit, so that walls and portals never drift out of sync.
55. As a GM, I want to place a portal by clicking its two ends on a wall, so that I set its exact width in one gesture.
56. As a GM, I want holding Alt to let go of the wall while placing a portal or dragging its end, so that I can make a freestanding portal anywhere, even starting on a wall.

### Responsive drawing (wave 2)

45. As a GM, I want new and dragged points to snap to nearby wall points and portal ends, so that walls meet cleanly.
57. As a GM, I want points to snap onto wall and outline sections too, not only their points, so that a new wall can meet an existing one part-way along it.
46. As a GM, I want to toggle snapping in the toolbar (on by default), so that I can turn it off for fine work.
47. As a GM, I want holding Alt to bypass snapping for a moment, so that I don't keep toggling it.
48. As a GM, I want the snap target highlighted before I click, so that I know what will happen.
49. As a GM, I want the draw tool to show the segment from the last point to the cursor, so that I see the wall before committing it.
50. As a GM, I want each tool to show a one-line hint for the next step (for example "Click next point, double-click to finish, Backspace to undo point"), so that I don't have to guess the gestures.

### Portal rotation (last)

51. As a GM, I want a portal's exported rotation always to match its ends, so that doors import facing the right way.
52. As a GM, I want no rotation field that seems to do nothing, so that the editor only offers controls that work.

## Implementation Decisions

- **Two waves.** Wave 1 changes only behaviour that doesn't depend on layout: grid "Other", undo while drawing, point delete, the coordinate readout, and the Floor boundary inset. Wave 2 (co-visible editor, inventory, portals on walls, responsive drawing, rotation) is blocked by a prototype ticket.
- **Grid "Other".** The grid step gains an "Other" option with a whole-number pixels-per-grid field, next to the detected and runner-up sizes. It feeds the same preview/confirm path as a picked size and triggers the same not-tiling warning. Decimals aren't supported.
- **Drawing is its own undo context.** While a wall is in progress, its points live outside the snapshot history. Backspace and Ctrl-Z pop the last point; Esc discards the wall. Ctrl-Z and Ctrl-Y fall through to the history only when no wall is in progress. Finishing a wall records one snapshot.
- **Point delete.** Point delete is a new edit on walls and object outlines: deleting a middle point joins its neighbours, deleting an end point shortens the line, and a line left with fewer than two points is removed. It's one history snapshot.
- **Coordinate readout.** The status area shows the cursor's battlemat-pixel coordinates and grid cell, computed through the existing view transform so it holds under zoom and pan.
- **Floor boundary inset.** Floor boundary detection offsets the traced line into the wall by 0.05 × grid. After contour simplification, no segment may cross the floor mask; where one does, that stretch is simplified more finely. Paired edges is unchanged. The glossary already describes Floor boundary walls as sitting just inside the drawn wall.
- **Prototype.** A throwaway single HTML page with a fake battlemat and fake draft, kept next to this spec. It covers the co-visible editor, single toolbar and shortcuts, inventory with sign-off headers, cross-category selection (priority plus Tab cycling), wall drawing with preview, snap, hints, and Backspace, and portal placement on a wall with cut/heal. It compares two placement gestures: (a) two clicks on a wall mark the portal ends and cut between them; (c) one click on a wall places a one-grid portal centred there, then its ends are dragged. Its findings may revise the wave-2 decisions below and are recorded on the prototype ticket. **Settled on [ticket 06](./issues/06-co-visible-editor-prototype.md):** gesture (a), a selection popup, Alt letting go of walls, and snapping to sections, all folded into the decisions below. The prototype itself is kept on the `prototype/co-visible-editor` branch.
- **Co-visible editor.** The Walls/Portals/Lights review steps stop deciding what's drawn and which tools are offered. Walls, object outlines, and portals are always drawn; lights have a toggle. One toolbar holds every tool, with shortcuts V/W/P/L/Esc. Sign-off stays per feature category and export gating is unchanged. See [ADR 0002](../../docs/adr/0002-one-co-visible-editor.md).
- **Selection popup.** Selecting a light or a portal opens a popup beside it, placed clear of the portal's ends so they stay draggable. A light's popup holds range, intensity, colour, and shadows. A portal's popup switches door/window and shows the wall it sits on (or "freestanding") and its width. Both have Delete and close (×/Esc). The popup hides while dragging or mid-gesture. It replaces the per-category attribute panels: positions and portal ends are edited by dragging, the numeric coordinate fields go, and typed values wait for CAD-style value entry (#14). Each popup change is one history snapshot and withdraws that category's sign-off.
- **Selection.** A click picks the nearest feature within a screen-space radius, by priority: point > portal > wall line > object outline > light. Tab cycles the candidates under the cursor.
- **Inventory.** A collapsible side panel with groups Walls (Structural, Object outlines), Portals, and Lights. Clicking an item selects it and pans to it; hovering highlights it; each group has a visibility toggle. Category sign-off moves into the group headers. Object outlines don't become a feature category.
- **Portal-wall link.** Portals are placed with gesture (a): the first click on a wall marks one end, and the second end slides along that same wall. Holding Alt on either click lets go of the wall. A portal is on a wall when both its ends lie on the same structural wall, and it then cuts that wall between its ends, as detection already does. Otherwise it's freestanding: the existing freestanding flag follows from this rule instead of being set by hand. Deleting the portal heals the wall. Dragging an end slides it along its wall and re-cuts it; Alt-dragging pulls the end off the wall, which frees the portal and heals the wall, and dragging it back onto the wall attaches it again. Each portal edit and its cut/heal are one history snapshot. A cut or heal also withdraws the walls sign-off, because the exported walls change. The prototype kept walls whole and derived the cut from the portal ends, so healing needs no bookkeeping. That's a suggestion for ticket 09, not a decision.
- **Snapping.** New and dragged points snap to existing wall/outline points and portal ends within about 8 screen pixels. When none is in range, they snap to the nearest point on a wall or outline section within the same radius. A point target is highlighted with a ring and a section target with a square. Snapping is toggled in the toolbar (on by default), and holding Alt bypasses both kinds. There's no snap-to-grid.
- **Preview and hints.** The draw tool always shows a rubber-band segment from the last point to the cursor. Every tool shows a one-line hint for its next step.
- **Portal rotation, last.** Rotation is derived from the portal's ends (atan2) at export, and the rotation field is removed; the selection popup has none. If the new portal workflow makes this moot, the ticket resolves that way. It's blocked by the portal-wall link.

## Testing Decisions

- Tests check external behaviour only: what the GM sees and gets from the page or the detect API, never internal state shapes.
- **Browser e2e (Playwright), the main seam.** It covers grid "Other" (typed size reaches the grid preview and confirm), undo while drawing (Backspace/Ctrl-Z pop points, earlier edits survive, Esc cancels), point delete (join, shorten, removal under two points), the coordinate readout under zoom, and in wave 2 co-visibility, tool shortcuts, inventory select/hover/sign-off, the selection popup (light settings, portal type), portal placement with gesture (a) and Alt letting go of the wall, portal cut/heal with undo, snapping to points and sections and Alt bypass, and hints. Prior art: the existing e2e suite, which serves the app with uvicorn and drives the canvas with Playwright, including pixel-colour probes on the canvas.
- **Detect API.** The Floor boundary inset gets a synthetic battlemat (a floor area enclosed by drawn walls, including a curved wall). The test asserts that no returned wall point or sampled segment point lies on floor pixels and that walls lie within the drawn wall band. Prior art: the existing detect API tests, which post synthetic images and check strategy and walls.
- **Benchmark scoring, by hand.** Run the scoring command before and after the inset and record per-map wall scores for 01–03 on the ticket; no regression is allowed. This isn't an automated test.
- The prototype isn't tested.

## Out of Scope

- CAD-style keyboard value entry while editing (#14). It's deferred to a later effort.
- Detection quality on 04 Lake Tower and 05 Bone Crypt (#18). It goes to a separate research effort in `.scratch/detection-quality/`, starting from recorded per-map, per-strategy benchmark scores.
- Snap-to-grid.
- Decimal pixels-per-grid.
- Changes to Paired edges placement.
- Any change to the feature categories, the sign-off rules, or export gating.

## Further Notes

- #9 (walls looking broken) is treated as a side effect of the one-category-at-a-time view. After the co-visible editor lands, re-check 01–05; file a ticket only if gaps remain.
- The ADR "one co-visible editor replaces the per-category review steps" was deferred until the prototype confirmed the direction. It's now written: [ADR 0002](../../docs/adr/0002-one-co-visible-editor.md).
- Mapping of notes to this spec: #1, #8 → Floor boundary inset; #2 → point delete; #3, #5, #6 → responsive drawing; #4, #7 → portal-wall link; #9 → re-check; #10, #11 → portal rotation; #12 → grid "Other"; #13 → coordinate readout; #15 → co-visible editor; #16 → inventory; #17 → undo while drawing.
