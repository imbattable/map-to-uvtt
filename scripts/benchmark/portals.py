"""Portal connection and two-state operation probes for benchmark review.

Checks each intended portal's endpoints against structural walls within numeric
precision (including T-junctions along a segment) and verifies the designated
crossing is blocked when the portal is closed and clear when it is open.
"""

import math
from dataclasses import dataclass
from typing import Any, Literal

from scripts.benchmark.geometry import (
    EPS as _EPS,
)
from scripts.benchmark.geometry import (
    Point,
)
from scripts.benchmark.geometry import (
    parse_point as _parse_point,
)
from scripts.benchmark.geometry import (
    portal_segments as _portal_segments,
)
from scripts.benchmark.geometry import (
    project_point_to_segment as _project_point_to_segment,
)
from scripts.benchmark.geometry import (
    segment_intersection as _segment_intersection,
)
from scripts.benchmark.geometry import (
    wall_segments as _wall_segments,
)

PortalExpected = Literal["operable"]

_VALID_PORTAL_EXPECTED = frozenset({"operable"})
CONTACT_TOL = 1e-6


@dataclass(frozen=True)
class PortalProbe:
    id: str
    case: str
    kind: Literal["portal"]
    start: Point
    end: Point
    expected: PortalExpected
    note: str = ""

    def definition_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "from": [self.start[0], self.start[1]],
            "to": [self.end[0], self.end[1]],
            "expected": self.expected,
        }


def parse_portal_probe(raw: dict[str, Any], probe_id: str, case_id: str, note: str) -> PortalProbe:
    start = _parse_point(raw.get("from"), f"probe {probe_id!r} 'from'")
    end = _parse_point(raw.get("to"), f"probe {probe_id!r} 'to'")
    if math.dist(start, end) <= _EPS:
        raise ValueError(f"Invalid portal probe {probe_id!r}: zero-length crossing.")

    expected = raw.get("expected")
    if expected not in _VALID_PORTAL_EXPECTED:
        raise ValueError(
            f"Invalid expected outcome for probe {probe_id!r}: {expected!r} (expected 'operable')."
        )

    return PortalProbe(
        id=probe_id,
        case=case_id,
        kind="portal",
        start=start,
        end=end,
        expected=expected,
        note=note,
    )


def _unique_intersections(
    start: Point, end: Point, segments: list[tuple[Point, Point]]
) -> list[list[float]]:
    hits: list[tuple[float, Point]] = []
    for a, b in segments:
        hit = _segment_intersection(start, end, a, b)
        if hit is not None:
            hits.append(hit)
    hits.sort(key=lambda item: item[0])
    unique: list[list[float]] = []
    for _, pt in hits:
        if not unique or math.dist((unique[-1][0], unique[-1][1]), pt) > 1e-6:
            unique.append([pt[0], pt[1]])
    return unique


def _check_endpoint_contact(pt: Point, wall_segments: list[tuple[Point, Point]]) -> dict[str, Any]:
    if not wall_segments:
        return {
            "point": [pt[0], pt[1]],
            "connected": False,
            "distance": None,
            "nearest_wall_point": None,
        }
    best_dist = math.inf
    best_wall_pt = wall_segments[0][0]
    for a, b in wall_segments:
        proj = _project_point_to_segment(pt, a, b)
        dist = math.dist(pt, proj)
        if dist < best_dist:
            best_dist = dist
            best_wall_pt = proj
    return {
        "point": [pt[0], pt[1]],
        "connected": best_dist <= CONTACT_TOL,
        "distance": best_dist,
        "nearest_wall_point": [best_wall_pt[0], best_wall_pt[1]],
    }


def evaluate_portal_probe(
    probe: PortalProbe,
    structural_walls: list[list[Point]],
    portals: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate portal endpoint contact and two-state (closed/open) crossing."""
    wall_segs = _wall_segments(structural_walls)
    portal_segs = _portal_segments(portals)

    matched_portals = [
        seg
        for seg in portal_segs
        if _segment_intersection(probe.start, probe.end, *seg) is not None
    ]
    portal_present = bool(matched_portals)

    closed_hits = _unique_intersections(probe.start, probe.end, wall_segs + portal_segs)
    closed_actual = "blocked" if closed_hits else "clear"
    closed_passed = closed_actual == "blocked"

    open_hits = _unique_intersections(probe.start, probe.end, wall_segs)
    open_actual = "blocked" if open_hits else "clear"
    open_passed = open_actual == "clear"

    endpoints: list[dict[str, Any]] = []
    for pa, pb in matched_portals:
        endpoints.append(_check_endpoint_contact(pa, wall_segs))
        endpoints.append(_check_endpoint_contact(pb, wall_segs))
    failed_endpoints = [ep for ep in endpoints if not ep["connected"]]

    passed = portal_present and closed_passed and open_passed and not failed_endpoints

    reasons: list[str] = []
    if not portal_present:
        reasons.append("missing expected portal")
    if not closed_passed:
        reasons.append("closed crossing is clear")
    if not open_passed:
        first = open_hits[0]
        reasons.append(f"open crossing blocked at ({first[0]:.2f}, {first[1]:.2f})")
    if failed_endpoints:
        dists = [ep["distance"] for ep in failed_endpoints if ep["distance"] is not None]
        if dists:
            max_gap = max(dists)
            noun = "endpoint" if len(failed_endpoints) == 1 else "endpoints"
            reasons.append(
                f"{len(failed_endpoints)} detached portal {noun} (max gap {max_gap:.3f} grid)"
            )
        else:
            reasons.append("detached portal endpoint (no structural walls)")

    if passed:
        actual = "operable"
        summary = "portal connected and operable (closed blocked, open clear)"
    elif not portal_present:
        actual = "missing_portal"
        summary = "; ".join(reasons)
    else:
        failure_kinds: list[str] = []
        if not closed_passed:
            failure_kinds.append("clear_when_closed")
        if not open_passed:
            failure_kinds.append("obstructed_open")
        if failed_endpoints:
            failure_kinds.append("detached_endpoint")
        actual = failure_kinds[0] if len(failure_kinds) == 1 else "multiple_defects"
        summary = "; ".join(reasons)

    evidence: dict[str, Any] = {
        "portal_present": portal_present,
        "matched_portals": [[[pa[0], pa[1]], [pb[0], pb[1]]] for pa, pb in matched_portals],
        "closed": {
            "expected": "blocked",
            "actual": closed_actual,
            "passed": closed_passed,
            "intersections": closed_hits,
            "first_intersection": closed_hits[0] if closed_hits else None,
        },
        "open": {
            "expected": "clear",
            "actual": open_actual,
            "passed": open_passed,
            "intersections": open_hits,
            "first_intersection": open_hits[0] if open_hits else None,
        },
        "endpoints": endpoints,
        "failed_endpoints": failed_endpoints,
    }

    return {
        **probe.definition_dict(),
        "actual": actual,
        "passed": passed,
        "summary": summary,
        "evidence": evidence,
    }
