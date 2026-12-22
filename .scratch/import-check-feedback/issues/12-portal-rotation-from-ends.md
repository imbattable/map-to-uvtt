# 12: Portal rotation from ends

Spec: [Import-check feedback](../spec.md)

**What to build:** A portal's exported rotation always matches its ends. Today the rotation field changes nothing on the canvas, and a hand-added portal always exports with rotation 0. The fix derives rotation from the ends (atan2) at export. Ticket 07 already removes the rotation field along with the attribute panels, so this ticket only checks it's gone. If the portal workflow from ticket 09 already makes this moot, resolve the ticket with a note saying so.

**Blocked by:** 09 (Portals cut and heal walls).

**Status:** resolved

- [x] Exported portal rotation equals the angle of its ends, for detected and hand-added portals
- [x] The editor no longer offers a rotation field
- [x] Export test: a hand-added diagonal portal exports with a non-zero rotation that matches its ends

## Comments

- 2026-11-23: Backend `export.py` now derives portal `rotation` via atan2 of its ends (sent value ignored), so detected, hand-added, moved and re-ended portals all match. Rotation field already removed by 07 (no `rotation` in index.html). Tests in `tests/test_export.py` (diagonal + reversed portals).
