# One co-visible editor replaces the per-category review steps

The review used to show one feature category at a time: the Walls, Portals, and Lights steps each decided what was drawn and which tools were offered. Correcting a draft that way hid how walls, object outlines, and portals fit together. Walls even looked broken where a hidden portal filled the gap. Now one editor draws walls, object outlines, and portals together at all times, with a toggle for lights. One toolbar holds every tool, and a click selects whatever feature is under it, of any category. A collapsible inventory lists every feature, and a popup beside the selected light or portal holds its settings. Sign-off stays per feature category and moves into the inventory's group headers, so export gating is unchanged. The [co-visible editor prototype](../../.scratch/import-check-feedback/issues/06-co-visible-editor-prototype.md) confirmed the direction with the GM, and its source is on the `prototype/co-visible-editor` branch. This reverses the guided three-step review chosen in the [first review UI prototype](../../.scratch/battlemat-to-uvtt/issues/06-review-ui-prototype.md).

## Considered Options

- **Keep the guided steps and show the other categories greyed out**: less to rebuild, but tools stay split across steps and the GM still has to switch steps to fix a wall next to a door.
- **Separate sign-off for object outlines**: rejected, because the feature categories and the sign-off rules stay as they are; object outlines remain under the walls sign-off.
