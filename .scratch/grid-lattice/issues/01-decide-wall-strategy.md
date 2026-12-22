# 01: Decide whether to pursue a grid-lattice wall strategy

**Status:** resolved

**Blocked by:** None.

**Decision:** Should a separate spec explore building connected walls from grid lattice scores, using those scores to filter Paired edges, or neither?

[Detection quality 08](../../detection-quality/issues/08-test-grid-lattice-evidence.md#comments) passed its strip-ranking threshold on both Lake Tower and Bone Crypt. That does not show how many false walls would reach the GM, whether corners close, or whether portal gaps survive.

Record the choice and rationale here. If proceeding, identify how to compare structural wall precision and recall, joins and portals against both existing wall strategies on each benchmark battlemat. Keep 03 Hollow Deeps on its contour path. This decision does not implement a strategy or merge the throwaway script.

## Answer

Defer both options. At `1bfd0f0`, Paired edges recovers Lake Tower's curved walls
and all five portals. Floor boundary follows Bone Crypt's repeated floor tiles
and reveals the upright brickwork. Ranking individual strips does not establish
that another strategy or filter would improve connected walls on either map.
Keep Hollow Deeps on its contour path and leave the prototype out of production.

Reopen if a new battlemat shows a repeatable grid-aligned failure in both
strategies. Use the [benchmark tooling spec](../../benchmark-tooling/spec.md)
to compare joins, portals and visibility as well as wall scores.
