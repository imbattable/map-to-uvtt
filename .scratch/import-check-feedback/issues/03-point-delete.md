# 03: Point delete

Spec: [Import-check feedback](../spec.md)

**What to build:** The GM selects one point of a wall or object outline and deletes it, without removing the whole line.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] A single point of a wall or object outline can be selected and deleted
- [ ] Deleting a middle point joins its two neighbours
- [ ] Deleting an end point shortens the line
- [ ] A line left with fewer than two points is removed
- [ ] Point delete is one undo step
- [ ] Browser e2e test covers the middle, end, and under-two-points cases

## Comments

- 2026-11-22: Resolved. Built via `/implement-spec` on `import-check-feedback`; code-review findings fixed in `202affc`.
