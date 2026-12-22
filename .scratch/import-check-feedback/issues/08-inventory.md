# 08: Inventory with sign-off in headers

Spec: [Import-check feedback](../spec.md)

**What to build:** A collapsible side panel lists every feature by group: Walls (Structural, Object outlines), Portals, and Lights. Clicking an item selects it and pans it into view, hovering highlights it on the canvas, and each group has a visibility toggle. Each feature category's sign-off moves into its group header. Object outlines stay under the walls sign-off. Confirmed on ticket 06 as is: the GM especially liked hover highlighting. Feature settings live in the selection popup (ticket 07), not in the inventory.

**Blocked by:** 06 (Co-visible editor prototype).

**Status:** resolved

- [x] The inventory lists every feature in collapsible groups Walls (Structural, Object outlines), Portals, and Lights, and stays in sync with edits and undo
- [x] Clicking an item selects it and pans it into view
- [x] Hovering an item highlights it on the canvas
- [x] Each group has a visibility toggle
- [x] Sign-off for walls, portals, and lights lives in the group headers; export gating is unchanged
- [x] Browser e2e tests cover select-and-pan, a visibility toggle, and sign-off from a header

## Comments

**2026-11-23:** Built on `ticket/07`. `inventory.js` renders the side panel (`#inventory` inside `#review`, collapsible via `#review-toggle`); groups Walls (Structural, Object outlines), Portals, Lights, each with `.collapse`, a Show checkbox (`#show-walls|structural|outlines|portals|lights`, bound to the `visible` object; the old toolbar lights toggle moved here), and the `#signoff-*` buttons now sit in the Walls, Portals, and Lights headers (ids and export gating unchanged).
- Click selects (re-showing a hidden group), switches to Select, and centres the view on the feature at the current zoom. Hover outlines the feature in white on the canvas (also on keyboard focus).
- The list rebuilds only when labels change, so it follows edits and undo; the selected feature's item is marked `.selected`.
- Wall strategy, outlines-as-walls, and ambient settings stay above the inventory.