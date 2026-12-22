"""Shared 2D grid-unit geometry primitives and active-segment helpers for benchmark probes."""

import math
from collections.abc import Iterator
from typing import Any, Literal

Point = tuple[float, float]
PortalState = Literal["closed", "open", "default"]
BlockerKind = Literal["structural_wall", "portal"]

EPS = 1e-9
VALID_PORTAL_STATES = frozenset({"closed", "open", "default"})


def parse_point(value: Any, label: str, *, error_cls: type[Exception] = ValueError) -> Point:
    """Parse and validate a finite 2D [x, y] coordinate."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise error_cls(f"Invalid coordinate for {label}: expected [x, y].")
    coords: list[float] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise error_cls(f"Invalid coordinate value for {label}: {item!r}.")
        num = float(item)
        if not math.isfinite(num):
            raise error_cls(f"Non-finite coordinate value for {label}: {item!r}.")
        coords.append(num)
    return (coords[0], coords[1])


def cross(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def segment_intersection(p: Point, q: Point, a: Point, b: Point) -> tuple[float, Point] | None:
    """Return (t_along_pq, point) if segment p->q intersects a->b within numeric precision."""
    rx, ry = q[0] - p[0], q[1] - p[1]
    sx, sy = b[0] - a[0], b[1] - a[1]
    rxs = cross(rx, ry, sx, sy)
    qpx, qpy = a[0] - p[0], a[1] - p[1]

    if abs(rxs) > EPS:
        t = cross(qpx, qpy, sx, sy) / rxs
        u = cross(qpx, qpy, rx, ry) / rxs
        if -EPS <= t <= 1.0 + EPS and -EPS <= u <= 1.0 + EPS:
            tc = min(1.0, max(0.0, t))
            return (tc, (p[0] + tc * rx, p[1] + tc * ry))
        return None

    r_len_sq = rx * rx + ry * ry
    if r_len_sq <= EPS:
        return None
    perp = abs(cross(qpx, qpy, rx, ry)) / math.sqrt(r_len_sq)
    if perp > EPS:
        return None

    t0 = ((a[0] - p[0]) * rx + (a[1] - p[1]) * ry) / r_len_sq
    t1 = ((b[0] - p[0]) * rx + (b[1] - p[1]) * ry) / r_len_sq
    lo = max(0.0, min(t0, t1))
    hi = min(1.0, max(t0, t1))
    if lo <= hi + EPS:
        tc = min(1.0, max(0.0, lo))
        return (tc, (p[0] + tc * rx, p[1] + tc * ry))
    return None


def project_point_to_segment(pt: Point, a: Point, b: Point) -> Point:
    """Project pt onto segment a->b, clamped to endpoints."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    denom = dx * dx + dy * dy
    if denom <= EPS:
        return a
    t = ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / denom
    t = min(1.0, max(0.0, t))
    return (a[0] + t * dx, a[1] + t * dy)


def wall_segments(structural_walls: list[list[Point]]) -> list[tuple[Point, Point]]:
    """Extract non-degenerate segments from structural wall polylines."""
    segments: list[tuple[Point, Point]] = []
    for line in structural_walls:
        for a, b in zip(line, line[1:], strict=False):
            pa = (float(a[0]), float(a[1]))
            pb = (float(b[0]), float(b[1]))
            if math.dist(pa, pb) > EPS:
                segments.append((pa, pb))
    return segments


def portal_segments(
    portals: list[dict[str, Any]], portal_state: PortalState = "closed"
) -> list[tuple[Point, Point]]:
    """Extract active non-degenerate portal segments for the requested portal state."""
    if portal_state == "open":
        return []
    segments: list[tuple[Point, Point]] = []
    for portal in portals:
        if portal_state == "default" and not bool(portal.get("closed", True)):
            continue
        if "bounds" in portal:
            raw_a, raw_b = portal["bounds"][0], portal["bounds"][1]
        else:
            raw_a, raw_b = portal["a"], portal["b"]
        pa = (float(raw_a[0]), float(raw_a[1]))
        pb = (float(raw_b[0]), float(raw_b[1]))
        if math.dist(pa, pb) > EPS:
            segments.append((pa, pb))
    return segments


def iter_blocking_segments(
    structural_walls: list[list[Point]],
    portals: list[dict[str, Any]],
    portal_state: PortalState,
) -> Iterator[tuple[Point, Point, BlockerKind]]:
    """Yield active (a, b, kind) blocking segments for structural walls and portals."""
    for pa, pb in wall_segments(structural_walls):
        yield (pa, pb, "structural_wall")
    for pa, pb in portal_segments(portals, portal_state):
        yield (pa, pb, "portal")


def collect_blocking_segments(
    structural_walls: list[list[Point]],
    portals: list[dict[str, Any]],
    portal_state: PortalState,
) -> list[tuple[Point, Point]]:
    """Collect structural wall and active portal segments; object outlines are excluded."""
    return [
        (pa, pb) for pa, pb, _ in iter_blocking_segments(structural_walls, portals, portal_state)
    ]


def to_px(point: tuple[float, float] | list[float], ppg: float) -> tuple[int, int]:
    """Convert a grid-unit coordinate to integer pixel coordinates."""
    return (round(float(point[0]) * ppg), round(float(point[1]) * ppg))
