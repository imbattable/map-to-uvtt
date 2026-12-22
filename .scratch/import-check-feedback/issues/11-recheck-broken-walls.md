# 11: Re-check broken walls on 01–05

Spec: [Import-check feedback](../spec.md)

**What to build:** Walls looked broken during the first import check, with small empty stretches (#9 in notes.md). The guess is that this came from seeing only one feature category at a time. With the co-visible editor, the GM re-inspects the five core benchmark maps to confirm that. HITL.

**Blocked by:** 07 (Co-visible editor, single toolbar, and selection).

**Status:** resolved

- [x] Draft of each of 01–05 inspected in the co-visible editor
- [x] Result recorded as a dated comment on this ticket
- [x] Any remaining gaps filed as a new ticket, then moved to [detection-quality ticket 02](../../detection-quality/issues/02-wall-sections-detected-as-outlines.md)

## Comments

**2026-11-24, GM:** The guess was wrong. Co-visibility makes the gaps easier to see, but they're real. Some stretches of solid wall come out of detection as object outlines, or as a portal overlaid on an outline. Seen on 01 (Floor boundary), 02 (Wall centreline) and 03. 01 also has dents where wall points sit on the floor side of the drawn wall. 04 and 05 are still unusable; that belongs to [detection-quality ticket 01](../../detection-quality/issues/01-why-04-05-score-badly.md). Details are in #7 of the [co-visible editor feedback notes](../../co-visible-editor-feedback/notes.md), and the gaps are filed as [detection-quality ticket 02](../../detection-quality/issues/02-wall-sections-detected-as-outlines.md) (first filed here as ticket 13, then moved).
