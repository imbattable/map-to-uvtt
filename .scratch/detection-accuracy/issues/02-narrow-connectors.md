# 02: Recover doors in narrow connectors

**What to build:** When a narrow corridor meets a room, the GM gets a usable door where the battlemat shows one, without closing unmarked openings.

**Blocked by:** 01: Freeze reviewed baselines

**Status:** resolved

- [x] Start with failing synthetic examples of a narrow connector with a door and a similar open passage. Use general image evidence, not map identity or answer keys.
- [x] Auto matches all 12 Cinder Sanctum portals on each of the gridded and gridless exports and all 11 Weeping Crypt portals, with no misses or extras.
- [x] Selected doors touch structural walls at both ends, block the crossing when closed and clear it when open. Check adjacent sight lines and open passages. Limit wall changes to portal attachment and operation.
- [x] Compare both strategies and Auto with the frozen references, inspect overlays and available fog previews, and enforce the spec's regression rules. Record before/after evidence and any blocking examples.

## Comments

Auto TP/FN/FP: Cinder gridded 1/11/4 and gridless 2/10/4 both became
12/0/0; Weeping stayed 11/0/0. All 16 selected Auto door checks pass,
including both ends and both states. No new failed probes; Weeping's
pre-existing lower SW enclosure failure remains. All five core cases exit 0.

The 19-case comparison exits 1 only on Cinder `max_dent` (floor and Auto):
0.260416 gridded and 0.302083 gridless became 0.34375. A recovered door
now brings an unchanged chamfer into the measurement. This candidate-only
change does not fail the ticket's Auto gates. No exception applied.
Local evidence: `benchmark\da-20261220\da02-connector4\assessment.txt`,
`summary.md`, per-case comparisons, overlays and available fog previews.
