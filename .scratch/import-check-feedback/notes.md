# Feedback from import check/using the tool for the first time

The tool was run for the first time to resolve ticket 16. During this, the following feedback was recorded. The feedback is given in no particular order, written down as it was collected.

1. move the fog line "inside" the wall a few pixels when using the floor outline method
2. removing a single point of a wall chain should be possible
3. points should snap together when close (toggleable)
4. walls & portals need to be edited together to properly work
5. feedback or instructions shown to user while using a command, e.g. when adding a wall "click for first/next point, double click for last point"
6. show what the wall would look like when clicking at the current mouse position, more "responsive" editing
7. portals should be drawn or marked on a portion of wall to make them seamless
8. check created walls are always on the "inside" of the detected wall, not on the floor with the floor outline method. For example in the map 03 Hollow Deeps, the detected walls cross the outline of the actual pixel walls in several places due to the "curvy" drawing
9. walls sometimes seem "broken" with small segments empty, but this is probably due to the UI only showing either walls or portals or object walls or lights
10. portal rotation does nothing in the UI
11. a manually exported portal does always have 0 deg rotation when imported, no matter what the value in the rotation field is
12. the grid needs a field for a manual value entry in case all guesses are wrong. 04 Lake Tower for example only had incorrect options (should have been 100)
13. show current mouse coordinates 
14. enable keyboard value entry while editing like in CAD software
15. keep all walls/object walls/portals visible at the same time when editing! Lights can be separate, since the radius circles would add too much clutter. This is a major departure from the current behavior, but the impression gotten from a lot of the previous observations, too
16. there should be a collapsable inventory of items by category (walls, object, portal, light), from which also selection could happen. Similar to collapsible inventories of objects in CAD tools
17. Undo behaves unexpected while adding a wall. ctrl-z undos (and then ctrl-shift-z redos) the edit before starting the wall drawing. there should be a way to undo the last wall point (with backspace).
18. detection quality is OK on maps 01-03, but very bad on 04 and 05 (both strategies).