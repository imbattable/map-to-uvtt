# 10: Snapping, preview, and hints

Spec: [Import-check feedback](../spec.md)

**What to build:** Drawing feels responsive. New and dragged points snap to nearby wall/outline points and portal ends, or, when none is in range, onto the nearest wall or outline section (settled on ticket 06). The snap target is highlighted. The draw tool shows a rubber-band segment from the last point to the cursor. Every tool shows a one-line hint for its next step (for example "Click next point, double-click to finish, Backspace to undo point").

**Blocked by:** 02 (Undo while drawing a wall), 07 (Co-visible editor, single toolbar, and selection).

**Status:** resolved

- [x] Points snap to wall/outline points and portal ends within about 8 screen pixels; no snap-to-grid
- [x] With no point in range, points snap onto the nearest wall or outline section within the same radius; a dragged point never snaps onto its own line
- [x] The snap target is highlighted before the click, with a ring for a point and a square for a section
- [x] Snapping has a toolbar toggle (on by default), and holding Alt bypasses both kinds
- [x] The draw tool always shows the segment from the last point to the cursor, snapped when snapping applies
- [x] Every tool shows a one-line hint that updates with the step
- [x] Browser e2e tests cover point and section snap, Alt bypass, the toggle, and hint text changing while drawing

## Comments

**2026-11-23:** Done. Pure helpers: `snap.js` (`snapTarget`: points/portal ends first, else nearest section, 8 screen px, skips the dragged wall/portal, includes in-progress wall points) and `hints.js` (`hintFor`). Snapping applies to wall drawing and wall-point/portal-end drags; `#snap-toggle` in the toolbar, Alt bypasses. Marker: yellow ring (point) / square (section); canvas `data-snap` = point/section/empty. Rubber band is a thin pink segment. `#tool-hint` shows the hint; portal hints are written for the two-click gesture and take `portalEnds` (ticket 09 should pass it and call `snapTarget` for the second-end/slide logic).
