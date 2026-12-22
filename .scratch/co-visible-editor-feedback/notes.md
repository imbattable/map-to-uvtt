# Feedback from using the co-visible editor

The co-visible editor from [import-check-feedback](../import-check-feedback/spec.md) (wave 2: tickets 07–10, 12) was used on the five core benchmark maps, alongside the re-check in [ticket 11](../import-check-feedback/issues/11-recheck-broken-walls.md). The feedback is given in no particular order, written down as it was collected.

## Re-check of broken walls (ticket 11)

- 01 Weeping Crypt: wall sections detected as object outlines, a portal over an outline, dents on the floor side (#7.1–7.3)
- 02 Sixth Facet: wall sections detected as object outlines, slim portals missed (#7.4–7.5)
- 03 Hollow Deeps: walls broken by object outlines (#7.6)
- 04 Lake Tower: a bit better with the manual grid, still unusable (#7.7)
- 05 Bone Crypt: unusable (#7.8)

Result: the broken walls are real detection errors, not a display artefact. Filed as [detection-quality ticket 02](../detection-quality/issues/02-wall-sections-detected-as-outlines.md); #5 and #7 are recorded in the [detection-quality notes](../detection-quality/notes.md).

## Feedback

1. moving the floor outline detected walls inside the maps drawn walls works nicely 
2. the hide panel/show panel functionality is useless (the outline still stays)
3. the grid selection can be moved into the side panel after first confirmation, under the same section as feet/square and ambient, to declutter the canvas
4. when a portal sits between two parallel walls, moving one of the portal endpoints should also move point of the wall it touches accordingly
5. When a portal sits between two parallel walls, rather than creating a dent in the walls, just make the portal line longer and keep the walls parallel
6. there is no way to draw object outlines. currently, only object outlines can be changed to structural walls when selected. give selected walls a popup similar to portals instead, where walls can be changed into object outlines and back
7. detection quality still bad (but better visible due to the co-visibility). This is probably where the "broken walls" come from
   1. for example 01, in the middle of the map at cells 12,15; 13,15; 11, 16; 12,16; 13,16; 11,17; 12,17; object outlines rather than solid walls (floor outline method)
   2. portal and object outline overlayed instead of solid wall in map 01 at 9,1; 10,1; 9,2; 10,2 (floor outline method)
   3. in 01 random "dents" in the walls where points are on the floor side insted of the wall side of the drawn walls
   4. in map 02 there are again sections of walls as object outlines instead of solid (inner vertical walls from 5,1 to 6,5 and 11,9 to 12,13. horizontal walls 6,8 to 7,9 and outer wall 1,13 to 1,14 ), using wall centreline strategy
   5. slim portals not detected in 02 using wall centreline strategy. Floor outline detects a few internal portals but not all
   6. 03 still has walls that are broken by object outlines in random places
   7. 04 detection got a bit better due to the more accurate manual grid setting (the map has 100 px/grid, detection is factors of 120 px). still not usable, through
   8. 05 also unusable
8. Coordinates are very nice, but should be moved all the way to the right in the header, since their current behavior moves the buttons when they appear/disappear  
