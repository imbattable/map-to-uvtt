"""Portal detection and clean-up step 5 (cut structural walls at portals), in grid units.

Ported from the detection bake-off prototype.
"""

import math
from collections import defaultdict
from dataclasses import dataclass

import cv2
import numpy as np

from map_to_uvtt.detection.common import Point, Polyline, Segment, resize_to_ppg
from map_to_uvtt.detection.wall_detect import PixelFloor

ANGLE_TOL = math.radians(5)
HOST_ANGLE_TOL = math.radians(10)
HOST_PERP_TOL = 0.35
GAP_MIN, GAP_MAX = 0.6, 1.6
GAP_WALL_MIN = 0.4  # shorter pieces are curve fragments, not the walls flanking a doorway
GAP_BLOCKED_TOL = 0.2  # a wall this close to a gap's middle means the gap is not open
CORRIDOR_DEPTH = 1.0  # perpendicular walls this deep on both sides mean an open corridor mouth
WALL_TOUCH_TOL = 0.4
DUPLICATE_DIST = 0.6
ROUND = 6

Portal = dict
Interval = tuple[float, float]


@dataclass(frozen=True)
class _OwnedSegment:
    segment: Segment
    wall: int
    closed: bool


@dataclass(frozen=True)
class _Projection:
    wall: int
    run: Segment
    along_a: float
    along_b: float


@dataclass
class PortalDraft:
    drawn_walls: list[Polyline]
    editor_walls: list[Polyline]
    portals: list[Portal]


def _pt(p: Point) -> Point:
    return (round(p[0], ROUND), round(p[1], ROUND))


def _owned_segments(walls: list[Polyline]) -> list[_OwnedSegment]:
    return [
        _OwnedSegment((a, b), wall_index, line[0] == line[-1])
        for wall_index, line in enumerate(walls)
        for a, b in zip(line, line[1:], strict=False)
    ]


def _closest_point(p: Point, seg: Segment) -> Point:
    (ax, ay), (bx, by) = seg
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / length2))
    return (ax + t * dx, ay + t * dy)


def _dist_to_segment(p: Point, seg: Segment) -> float:
    return math.dist(p, _closest_point(p, seg))


def _touches_wall(p: Point, segs: list[_OwnedSegment], tol: float) -> bool:
    return any(_dist_to_segment(p, s.segment) <= tol for s in segs)


def _axis_angle(a: Point, b: Point) -> float:
    return math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi


def _angle_diff(x: float, y: float) -> float:
    d = abs(x - y)
    return min(d, math.pi - d)


def _corridor_depth(walls: list[Polyline], pt: Point, seg: Segment, ux: float, uy: float) -> float:
    """Signed perpendicular run of the wall continuing from pt (excluding seg)."""
    nx, ny = -uy, ux
    best = 0.0
    for line in walls:
        closed = line[0] == line[-1]
        pts = line[:-1] if closed else line
        n = len(pts)
        for idx, p in enumerate(pts):
            if p != pt:
                continue
            for step in (-1, 1):
                nxt = (idx + step) % n if closed else idx + step
                if not (0 <= nxt < n) or {p, pts[nxt]} == {seg[0], seg[1]}:
                    continue
                cur = idx
                signed = 0.0
                for _ in range(n):
                    nxt2 = (cur + step) % n if closed else cur + step
                    if not (0 <= nxt2 < n):
                        break
                    a, b = pts[cur], pts[nxt2]
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    along = abs((b[0] - pt[0]) * ux + (b[1] - pt[1]) * uy)
                    proj = (b[0] - pt[0]) * nx + (b[1] - pt[1]) * ny
                    # A flared entrance can turn back towards the corridor on the next edge.
                    if abs(dx * nx + dy * ny) < abs(dx * ux + dy * uy) and along > GAP_WALL_MIN:
                        back = (nxt2 + step) % n if closed else nxt2 + step
                        if not 0 <= back < n or along > GAP_MAX / 2 or abs(proj) < along / 2:
                            break
                        rx, ry = pts[back]
                        if abs((rx - pt[0]) * ux + (ry - pt[1]) * uy) > GAP_WALL_MIN:
                            break
                    if signed != 0.0 and proj * signed < 0:
                        break
                    if abs(proj) > abs(signed):
                        signed = proj
                    cur = nxt2
                # A crosswall splits a continuous corridor side into two polylines.
                if not closed and cur in (0, n - 1) and 0 < abs(signed) < CORRIDOR_DEPTH:
                    for arm in walls:
                        if arm is line or pts[cur] not in (arm[0], arm[-1]):
                            continue
                        tip = arm[1] if arm[0] == pts[cur] else arm[-2]
                        across = (tip[0] - pt[0]) * nx + (tip[1] - pt[1]) * ny
                        drift = abs((tip[0] - pt[0]) * ux + (tip[1] - pt[1]) * uy)
                        if drift <= GAP_WALL_MIN and across * signed > signed**2:
                            signed = across
                if abs(signed) > abs(best):
                    best = signed
    return best


def _is_corridor_mouth(
    walls: list[Polyline], p: Point, seg1: Segment, q: Point, seg2: Segment, ux: float, uy: float
) -> bool:
    dp = _corridor_depth(walls, p, seg1, ux, uy)
    dq = _corridor_depth(walls, q, seg2, ux, uy)
    return dp * dq > 0 and min(abs(dp), abs(dq)) >= CORRIDOR_DEPTH


def _gap_portals(segs: list[_OwnedSegment], walls: list[Polyline]) -> list[tuple[Point, Point]]:
    """A gap of about one cell between the ends of two collinear walls is probably a doorway."""
    found = []
    for i, s1 in enumerate(segs):
        a, b = s1.segment
        if math.dist(a, b) < GAP_WALL_MIN:
            continue
        ang = _axis_angle(a, b)
        ux, uy = math.cos(ang), math.sin(ang)
        for s2 in segs[i + 1 :]:
            c, d = s2.segment
            if _angle_diff(ang, _axis_angle(c, d)) > ANGLE_TOL or math.dist(c, d) < GAP_WALL_MIN:
                continue
            # Opposite-facing segments on one closed loop span across its body, not a doorway.
            if (
                s1.closed
                and s2.wall == s1.wall
                and (b[0] - a[0]) * (d[0] - c[0]) + (b[1] - a[1]) * (d[1] - c[1]) < 0
            ):
                continue
            p, q = min(((p, q) for p in (a, b) for q in (c, d)), key=lambda pq: math.dist(*pq))
            off_axis = abs((q[0] - p[0]) * uy - (q[1] - p[1]) * ux)
            if GAP_MIN <= math.dist(p, q) <= GAP_MAX and off_axis < 0.2:
                mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                if not _touches_wall(mid, segs, GAP_BLOCKED_TOL) and not _is_corridor_mouth(
                    walls, p, (a, b), q, (c, d), ux, uy
                ):
                    found.append((p, q))
    return found


def _wood_mask(hsv: np.ndarray) -> np.ndarray:
    return cv2.inRange(hsv, (5, 90, 60), (25, 255, 220)) > 0


def _span_connector(a: Point, b: Point, segs: list[_OwnedSegment]) -> Segment | None:
    """Bridge inset walls without dragging a bar sideways to unrelated geometry."""

    def nearest(p: Point) -> Point:
        points = (_closest_point(p, s.segment) for s in segs)
        return min(points, key=lambda q: math.dist(p, q))

    left, right = nearest(a), nearest(b)
    mid = ((left[0] + right[0]) / 2, (left[1] + right[1]) / 2)
    if (
        GAP_MIN <= math.dist(left, right) <= GAP_MAX
        and max(math.dist(a, left), math.dist(b, right)) <= WALL_TOUCH_TOL
        and _angle_diff(_axis_angle(left, right), _axis_angle(a, b)) <= HOST_ANGLE_TOL
        and not _touches_wall(mid, segs, GAP_BLOCKED_TOL)
    ):
        return left, right
    return None


def _wood_portals(
    rgb: np.ndarray,
    ppg: float,
    segs: list[_OwnedSegment],
    pixel: PixelFloor | None,
    void_runs: list[Polyline] | None,
) -> tuple[list[Segment], dict[Segment, Segment]]:
    """Return door-sized bars and the subset already attached across a clear gap."""
    img, g = resize_to_ppg(rgb, ppg, 40)
    hsv = cv2.cvtColor(cv2.GaussianBlur(img, (0, 0), 1.0), cv2.COLOR_RGB2HSV)
    wood = _wood_mask(hsv).astype(np.uint8)
    found = []
    connectors: dict[Segment, Segment] = {}
    for a, b in _wood_bars(wood, g, pixel, require_solid=void_runs is not None):
        if _touches_wall(a, segs, WALL_TOUCH_TOL) and _touches_wall(b, segs, WALL_TOUCH_TOL):
            span = _span_connector(a, b, segs) if void_runs is not None else None
            if span is not None:
                connectors[span] = (a, b)
            found.append(span or (a, b))
    if void_runs is None:
        return found, connectors

    # Recover bars merged into warm floors, but never cut a solid wall on
    # local contrast alone: the bar must span a clear gap between walls.
    kernel = np.ones((g // 2, g // 2), np.uint8)
    contrast = cv2.morphologyEx(hsv[..., 1], cv2.MORPH_TOPHAT, kernel)
    for a, b in _wood_bars(wood & (contrast >= 30), g, pixel, require_solid=True):
        span = _span_connector(a, b, segs)
        if span is not None and _nearest_host(void_runs, *span) is None:
            connectors[span] = (a, b)
            found.append(span)
    return found, connectors


def _wood_bars(
    wood: np.ndarray, g: int, pixel: PixelFloor | None, *, require_solid: bool
) -> list[Segment]:
    wood = cv2.morphologyEx(wood, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    contours, _ = cv2.findContours(wood, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for c in contours:
        (cx, cy), (w, h), ang = cv2.minAreaRect(c)
        long_, short = max(w, h) / g, min(w, h) / g
        if not (0.5 <= long_ <= 1.4 and short <= 0.4 and long_ / max(short, 1e-3) >= 2.5):
            continue
        if pixel is not None:
            # A shelf wholly inside one walkable tile doesn't cross a wall.
            x, y, width, height = cv2.boundingRect(c)
            if x % g + width <= g and y % g + height <= g and pixel.floor[y // g, x // g]:
                continue
        # Broken patches along warm floor edges can have bar-shaped bounds.
        if require_solid and cv2.contourArea(c) < 2 * w * h / 3:
            continue
        rad = math.radians(ang if w >= h else ang + 90)
        dx, dy = math.cos(rad) * long_ / 2, math.sin(rad) * long_ / 2
        a, b = (cx / g - dx, cy / g - dy), (cx / g + dx, cy / g + dy)
        found.append((a, b))
    return found


def _upright_doors(
    rgb: np.ndarray, ppg: float, pixel: PixelFloor, walls: list[Polyline]
) -> tuple[list[Polyline], list[Segment]]:
    """Bring the divider down to the middle of a painted panel, leaving two jambs."""
    walls = walls.copy()
    doors: list[Segment] = []
    for r, c in np.argwhere(pixel.upright[1:] & pixel.floor[:-1]):
        y, x = int(r) + 1, int(c)
        tile = rgb[round(y * ppg) : round((y + 1) * ppg), round(x * ppg) : round((x + 1) * ppg)]
        wood = _wood_mask(cv2.cvtColor(tile, cv2.COLOR_RGB2HSV))
        # A tall, centred panel may be broken into several strips by metal hinges.
        columns = np.flatnonzero(wood.mean(axis=0) >= 0.5)
        if len(columns) < 0.4 * wood.shape[1]:
            continue
        # Allow thin hardware, but not separate wooden posts flanking masonry.
        if np.max(np.diff(columns)) - 1 > 0.1 * wood.shape[1]:
            continue
        left = int(columns[0]) / wood.shape[1]
        right = (int(columns[-1]) + 1) / wood.shape[1]
        if not (0.1 <= left <= 0.3 and 0.7 <= right <= 0.9):
            continue
        if wood[-len(wood) // 4 :, columns].mean() < 0.4:
            continue
        a, b = _pt((x + left, y)), _pt((x + right, y))
        door = ((a[0], y + 0.5), (b[0], y + 0.5))
        host = _nearest_host(walls, a, b)
        if host is None or host.run[0][1] != y or host.run[1][1] != y:
            continue
        line = walls[host.wall]
        i = line.index(host.run[0])
        jambs = [a, *door, b]
        if host.along_a > host.along_b:
            jambs.reverse()
        if jambs[0] == line[i]:
            jambs.pop(0)
        if jambs[-1] == line[i + 1]:
            jambs.pop()
        walls[host.wall] = line[: i + 1] + jambs + line[i + 1 :]
        doors.append(door)
    return walls, doors


def _dedupe(candidates: list[tuple[Point, Point]]) -> list[tuple[Point, Point]]:
    kept: list[tuple[Point, Point]] = []
    for a, b in candidates:
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if all(
            math.dist(mid, ((k[0][0] + k[1][0]) / 2, (k[0][1] + k[1][1]) / 2)) > DUPLICATE_DIST
            for k in kept
        ):
            kept.append((a, b))
    return kept


def _along(seg: Segment, p: Point) -> tuple[float, float, float]:
    """Return (distance along the segment, perpendicular offset, segment length) of p."""
    (ax, ay), (bx, by) = seg
    length = math.dist(seg[0], seg[1])
    ux, uy = (bx - ax) / length, (by - ay) / length
    return (p[0] - ax) * ux + (p[1] - ay) * uy, abs((p[0] - ax) * uy - (p[1] - ay) * ux), length


def _corners(wall: Polyline) -> Polyline:
    """Keep the ends of each continuous straight run, including across a ring's start."""
    if len(wall) < 3:
        return wall
    points = [wall[0]]
    for p, q in zip(wall[1:-1], wall[2:], strict=True):
        if _dist_to_segment(p, (points[-1], q)) > 1e-6:
            points.append(p)
    if wall[0] == wall[-1] and len(points) > 2:
        if _dist_to_segment(points[0], (points[-1], points[1])) <= 1e-6:
            return [*points[1:], points[1]]
    return [*points, wall[-1]]


def _nearest_host(walls: list[Polyline], a: Point, b: Point) -> _Projection | None:
    """Return the closest parallel wall and the distances along it of the two portal ends."""
    # Compare both faces before cutting: .scratch/detection-quality/research/autowall-review.md §5.5
    angle = _axis_angle(a, b)
    nearest = None
    distance = math.inf
    for i, wall in enumerate(walls):
        for seg in zip(wall, wall[1:], strict=False):
            if math.dist(*seg) < 1e-9 or _angle_diff(_axis_angle(*seg), angle) > HOST_ANGLE_TOL:
                continue
            ta, pa, length = _along(seg, a)
            tb, pb, _ = _along(seg, b)
            offset = (pa + pb) / 2
            if max(pa, pb) > HOST_PERP_TOL or offset >= distance:
                continue
            # Both ends must project onto this wall, but not span its two open ends.
            lo, hi = sorted((ta, tb))
            if lo < -1e-6 or hi > length + 1e-6:
                continue
            if len(wall) == 2 and lo <= 1e-6 and hi >= length - 1e-6:
                continue
            nearest = _Projection(i, seg, min(max(ta, 0.0), length), min(max(tb, 0.0), length))
            distance = offset
    return nearest


def _at(seg: Segment, t: float) -> Point:
    (ax, ay), (bx, by) = seg
    k = t / math.dist(*seg)
    return _pt((ax + (bx - ax) * k, ay + (by - ay) * k))


def _kept_intervals(length: float, cuts: list[Interval]) -> list[Interval]:
    kept = []
    t = 0.0
    for lo, hi in sorted([*cuts, (length, length)]):
        if lo - t > 1e-6:
            kept.append((t, lo))
        t = max(t, hi)
    return kept


def _cut_polyline(line: Polyline, cuts: dict[Segment, list[Interval]]) -> list[Polyline]:
    pieces: list[Polyline] = []
    current: Polyline = []
    for seg in zip(line, line[1:], strict=False):
        length = math.dist(*seg)
        for lo, hi in _kept_intervals(length, cuts.get(seg, [])):
            start, end = _at(seg, lo), _at(seg, hi)
            if current and current[-1] == start:
                current.append(end)
            else:
                if len(current) > 1:
                    pieces.append(current)
                current = [start, end]
    if len(current) > 1:
        pieces.append(current)
    if line[0] == line[-1] and len(pieces) > 1 and pieces[-1][-1] == pieces[0][0]:
        last = pieces.pop()
        pieces[0] = last + pieces[0][1:]
    return pieces


def _matches_gap(gap: Segment, bar: Segment) -> bool:
    """An inset leaf must still be centred, aligned and within reach of both jambs."""
    a, b = gap
    c, d = bar
    gap_mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    bar_mid = ((c[0] + d[0]) / 2, (c[1] + d[1]) / 2)
    return (
        _angle_diff(_axis_angle(a, b), _axis_angle(c, d)) <= HOST_ANGLE_TOL
        and math.dist(gap_mid, bar_mid) <= 0.15
        and math.dist(c, d) >= 2 * math.dist(a, b) / 3
        and max(_dist_to_segment(c, gap), _dist_to_segment(d, gap)) <= 0.15
        and max(_dist_to_segment(a, bar), _dist_to_segment(b, bar)) <= WALL_TOUCH_TOL
    )


def _frame_connector(
    rgb: np.ndarray, ppg: float, span: Segment, panel: Segment
) -> tuple[Segment, list[Polyline]]:
    """Stop each jamb at the visible edge of the passage, not at the door panel."""
    a, b = sorted(span)
    axis = 0 if a[1] == b[1] else 1
    if a[1 - axis] != b[1 - axis]:
        return (a, b), []
    image = rgb if axis == 0 else rgb.transpose(1, 0, 2)
    centre = round(a[1 - axis] * ppg)
    inner, outer = round(0.2 * ppg), round(0.35 * ppg)
    if centre < outer or centre + outer > len(image) or inner == outer:
        return (a, b), []
    # Both sides of the painted bar must support the same edge.
    ends = []
    for wall, tip, sign in zip((a, b), sorted(panel), (1, -1), strict=True):
        lo, hi = sorted((round(wall[axis] * ppg), round(tip[axis] * ppg)))
        if lo < 0 or hi > image.shape[1] or hi - lo < 2 or (tip[axis] - wall[axis]) * sign <= 0:
            return (a, b), []
        strips = (
            image[centre - outer : centre - inner, lo:hi],
            image[centre + inner : centre + outer, lo:hi],
        )
        contrast = np.linalg.norm(np.diff(np.stack(strips).astype(float), axis=2), axis=3)
        support = np.median(contrast, axis=1).min(axis=0)
        edges = np.flatnonzero(support >= 30)
        if not len(edges):
            return (a, b), []
        edge = edges[0] if sign == 1 else edges[-1]
        offset = (lo + edge + 1 - sign * 0.5) / ppg - a[axis]
        ends.append(_at((a, b), float(offset)))
    left, right = ends
    return (left, right), [[a, left], [right, b]]


def _place_candidates(
    walls: list[Polyline],
    candidates: list[tuple[Point, Point]],
    *,
    runs: list[Polyline] | None = None,
    connectors: dict[Segment, Segment] | None = None,
    rgb: np.ndarray | None = None,
    ppg: float = 0.0,
) -> PortalDraft:
    wall_runs = runs if runs is not None else [_corners(wall) for wall in walls]
    connector_map = connectors or {}
    cuts: list[dict[Segment, list[Interval]]] = [defaultdict(list) for _ in walls]
    cut_ends: dict[int, list[Point]] = defaultdict(list)
    portals: list[Portal] = []
    jambs: list[Polyline] = []
    for candidate in candidates:
        a, b = sorted(candidate)
        host = None if candidate in connector_map else _nearest_host(wall_runs, a, b)
        if candidate in connector_map and rgb is not None:
            (a, b), ends = _frame_connector(rgb, ppg, candidate, connector_map[candidate])
            jambs.extend(ends)
        if host is not None:
            lo, hi = sorted((host.along_a, host.along_b))
            cuts[host.wall][host.run].append((lo, hi))
            a, b = _at(host.run, host.along_a), _at(host.run, host.along_b)
            cut_ends[host.wall].extend((a, b))
        a, b = _pt(a), _pt(b)
        portals.append(
            {
                "position": _pt(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)),
                "bounds": [a, b],
                "rotation": round(math.atan2(b[1] - a[1], b[0] - a[0]), ROUND),
                "closed": True,
                "freestanding": host is None,
            }
        )
    drawn: list[Polyline] = []
    editable: list[Polyline] = []
    for i, line in enumerate(walls):
        if not cuts[i]:
            drawn.append(line)
            editable.append(line)
            continue
        pieces = _cut_polyline(wall_runs[i], cuts[i])
        # Keep the editor's perimeter direction: from the door's second end back to its first.
        if line[0] == line[-1] and len(pieces) == 1 and pieces[0][0] == cut_ends[i][0]:
            pieces[0].reverse()
        drawn.extend(pieces)
        # joinAtPortals needs both ends. A cut right to an open end loses one.
        ends = {p for piece in pieces for p in (piece[0], piece[-1])}
        editable.extend(pieces if ends.issuperset(cut_ends[i]) else [line])
    return PortalDraft(drawn + jambs, editable + jambs, portals)


def apply_portals(
    walls: list[Polyline],
    candidates: list[tuple[Point, Point]],
) -> PortalDraft:
    """Host and cut structural walls at portal candidates, returning drawn and editor walls."""
    return _place_candidates(walls, candidates)


def place_portals(
    rgb: np.ndarray,
    ppg: float,
    walls: list[Polyline],
    extra_candidates: list[tuple[Point, Point]] | None = None,
    *,
    include_gaps: bool = True,
    require_wood_gap: bool = False,
    pixel: PixelFloor | None = None,
    void_connectors: bool = False,
) -> PortalDraft:
    """Place portals once, retaining any host the editor cannot reconstruct from its cuts."""
    segs = _owned_segments(walls)
    if not segs:
        return PortalDraft(walls, walls, [])
    doors: list[Segment] = []
    if pixel is not None:
        walls, doors = _upright_doors(rgb, ppg, pixel, walls)
    runs = [_corners(wall) for wall in walls]
    wood, connectors = _wood_portals(rgb, ppg, segs, pixel, runs if void_connectors else None)
    gaps = _gap_portals(segs, walls) if pixel is None and include_gaps else []
    if require_wood_gap:
        # Mixed artwork: a plain wooden door still has both jambs, unlike
        # a brown furniture edge or an empty break between furnishings.
        base = [gap for gap in gaps if any(_matches_gap(gap, bar) for bar in wood)]
    else:
        base = doors + wood + gaps
    candidates = _dedupe(list(extra_candidates) + base if extra_candidates else base)
    return _place_candidates(walls, candidates, runs=runs, connectors=connectors, rgb=rgb, ppg=ppg)


def detect_portals(
    rgb: np.ndarray, ppg: float, structural: list[Polyline]
) -> tuple[list[Polyline], list[Portal]]:
    """Return the structural walls as drawn and the portals that cut them."""
    draft = place_portals(rgb, ppg, structural)
    return draft.drawn_walls, draft.portals
