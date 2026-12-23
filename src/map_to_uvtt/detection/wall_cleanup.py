"""Clean-up of raw detector segments into polyline walls, all in grid units."""

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from itertools import combinations

import numpy as np

from map_to_uvtt.detection.common import (
    Crossing,
    Point,
    Polyline,
    Segment,
    WallBand,
    connected_components,
)

SNAP_STEP = 0.5
SNAP_TOL = 0.15
OBJECT_MAX_SPAN = 2.0
ANGLE_TOL = math.radians(5)
PERP_TOL = 0.25
GAP_TOL = 0.35
WELD_TOL = 0.15
MAX_REACH = 0.4
MIN_JOIN_ANGLE = math.radians(15)
TIP_TOL = 0.01  # less than half a pixel at either working resolution
ROUND = 6
EPS = 1e-9


def _snap(v: float, limit: float) -> float:
    r = round(v / SNAP_STEP) * SNAP_STEP
    return r if v < limit and r <= limit and abs(r - v) <= SNAP_TOL + EPS else v


def _pt(x: float, y: float) -> Point:
    return (round(x, ROUND), round(y, ROUND))


def _line_cross(p: Segment, q: Segment) -> Point | None:
    (x1, y1), (x2, y2) = p
    (x3, y3), (x4, y4) = q
    d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(d) <= math.sin(MIN_JOIN_ANGLE) * math.dist(*p) * math.dist(*q):
        return None
    t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def merge_collinear(
    segments: Sequence[Segment | WallBand], blocked: Crossing | None
) -> tuple[list[Segment], dict[Point, float]]:
    """Fuse near-collinear or near-parallel-adjacent segments into one centred segment.

    A fused segment that `blocked` rejects is replaced by the group's original segments."""
    widths = {s.centreline: s.thickness for s in segments if isinstance(s, WallBand)}
    raw_segments = (s.centreline if isinstance(s, WallBand) else s for s in segments)
    segs = [s for s in raw_segments if math.dist(*s) > EPS]
    if not segs:
        return [], {}
    arr = np.array([[a[0], a[1], b[0], b[1]] for a, b in segs], dtype=float)
    n = len(arr)
    ang = np.arctan2(arr[:, 3] - arr[:, 1], arr[:, 2] - arr[:, 0]) % math.pi
    ux, uy = np.cos(ang), np.sin(ang)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n - 1):
        j = np.arange(i + 1, n)
        d = np.abs(ang[i] - ang[j])
        ok = np.minimum(d, math.pi - d) <= ANGLE_TOL
        j = j[ok]
        if not len(j):
            continue
        ax, ay, bx, by = arr[i]
        perp = np.maximum(
            np.abs((arr[j, 0] - ax) * uy[i] - (arr[j, 1] - ay) * ux[i]),
            np.abs((arr[j, 2] - ax) * uy[i] - (arr[j, 3] - ay) * ux[i]),
        )
        j = j[perp <= PERP_TOL]
        if not len(j):
            continue
        t1 = sorted([0.0, (bx - ax) * ux[i] + (by - ay) * uy[i]])
        u0 = (arr[j, 0] - ax) * ux[i] + (arr[j, 1] - ay) * uy[i]
        u1 = (arr[j, 2] - ax) * ux[i] + (arr[j, 3] - ay) * uy[i]
        gap = np.maximum(t1[0], np.minimum(u0, u1)) - np.minimum(t1[1], np.maximum(u0, u1))
        for k in j[gap <= GAP_TOL]:
            parent[find(i)] = find(int(k))

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)
    out: list[Segment] = []
    reach: dict[Point, float] = {}
    for idx in groups.values():
        lengths = np.hypot(arr[idx, 2] - arr[idx, 0], arr[idx, 3] - arr[idx, 1])
        # doubled angles handle the 0/pi wrap
        mean = (
            math.atan2(
                float(np.sum(lengths * np.sin(2 * ang[idx]))),
                float(np.sum(lengths * np.cos(2 * ang[idx]))),
            )
            / 2
        )
        dx, dy = math.cos(mean), math.sin(mean)
        total = float(lengths.sum())
        mx = float(np.sum(lengths * (arr[idx, 0] + arr[idx, 2]) / 2)) / total
        my = float(np.sum(lengths * (arr[idx, 1] + arr[idx, 3]) / 2)) / total
        xs = np.concatenate([arr[idx, 0], arr[idx, 2]])
        ys = np.concatenate([arr[idx, 1], arr[idx, 3]])
        ts = (xs - mx) * dx + (ys - my) * dy
        lo, hi = float(ts.min()), float(ts.max())
        raw = (_pt(mx + dx * lo, my + dy * lo), _pt(mx + dx * hi, my + dy * hi))
        if blocked is not None and blocked(raw):
            out.extend(segs[i] for i in idx)
        else:
            out.append(raw)
            # Each end inherits the band that contributed it, even on a tapered wall.
            for p, k in zip(raw, (ts.argmin(), ts.argmax()), strict=True):
                width = widths.get(segs[idx[int(k) % len(idx)]])
                if width is not None:
                    reach[p] = min(0.75 * width, MAX_REACH)
    return out, reach


def _nearby_sides(
    points: Iterable[Point], segs: list[Segment], margin: float
) -> Iterator[tuple[Point, list[Segment]]]:
    """Candidate sides whose bounding box is within margin of an end."""
    if not segs:
        return
    a, b = np.asarray(segs).transpose(1, 0, 2)
    lo, hi = np.minimum(a, b) - margin, np.maximum(a, b) + margin
    for p in points:
        near = np.flatnonzero(np.all((lo <= p) & (p <= hi), axis=1))
        yield p, [segs[i] for i in near if p not in segs[i]]


def _on_wall(p: Point, a: Point, b: Point) -> bool:
    return math.dist(a, p) + math.dist(p, b) <= math.dist(a, b) + EPS


def _join_ends(
    segs: list[Segment], reach: dict[Point, float], blocked: Crossing | None
) -> list[Segment]:
    # Extend-to-meet and node snapping: .scratch/detection-quality/research/autowall-review.md §5.1
    degree = Counter(p for seg in segs for p in seg)
    ends = {p: q for a, b in segs for p, q in ((a, b), (b, a)) if degree[p] == 1}
    ends = {
        p: ends[p]
        for p, sides in _nearby_sides(ends, segs, EPS)
        if not any(_on_wall(p, *s) for s in sides)
    }
    candidates: dict[Point, list[tuple[float, Point, Point]]] = defaultdict(list)
    for (p, a), (q, b) in combinations(ends.items(), 2):
        distance = math.dist(p, q)
        if distance > 2 * MAX_REACH:
            continue
        cross = _line_cross((p, a), (q, b))
        if cross is None or math.dist(p, cross) > reach.get(p, WELD_TOL) + EPS:
            continue
        if math.dist(q, cross) > reach.get(q, WELD_TOL) + EPS:
            continue
        node = _pt(*cross)
        if node in (a, b) or (blocked and (blocked((a, node)) or blocked((b, node)))):
            continue
        candidates[p].append((distance, q, node))
        candidates[q].append((distance, p, node))
    nearest = {p: min(choices) for p, choices in candidates.items()}
    moved = {p: cross for p, (_, q, cross) in nearest.items() if nearest[q][1] == p}
    corners = [(moved.get(a, a), moved.get(b, b)) for a, b in segs]
    free = ends.keys() - moved.keys()
    sides = []
    for group in connected_components(corners):
        # An open wall can have both ends resting on other walls' sides.
        degree = Counter(p for seg in group for p in seg)
        if 1 in degree.values():
            sides.extend(group)
        elif blocked is not None:
            # Floor contours form closed perimeter loops; allow open dividers to join them
            # while still excluding small closed object outlines.
            xs = [p[0] for seg in group for p in seg]
            ys = [p[1] for seg in group for p in seg]
            if max(max(xs) - min(xs), max(ys) - min(ys)) > OBJECT_MAX_SPAN:
                sides.extend(group)
    for p, nearby in _nearby_sides(free, sides, MAX_REACH):
        moved[p] = _extend_to_side(p, ends[p], nearby, reach.get(p, WELD_TOL), blocked)
    return [(moved.get(a, a), moved.get(b, b)) for a, b in segs]


def _continues_through(tail: Point, node: Point, arm: Segment) -> bool:
    if node not in arm:
        return False
    far = arm[0] if arm[1] == node else arm[1]
    dot = (tail[0] - node[0]) * (far[0] - node[0]) + (tail[1] - node[1]) * (far[1] - node[1])
    return dot <= -math.cos(ANGLE_TOL) * math.dist(tail, node) * math.dist(*arm)


def _extend_to_side(
    p: Point, tail: Point, walls: list[Segment], reach: float, blocked: Crossing | None
) -> Point:
    """Extend outwards to the nearest wall body. Junction splitting cuts it at this point."""
    best = p
    for side in walls:
        cross = _line_cross((tail, p), side)
        if cross is None or math.dist(p, cross) > reach + EPS:
            continue
        if (cross[0] - p[0]) * (p[0] - tail[0]) + (cross[1] - p[1]) * (p[1] - tail[1]) < 0:
            if blocked is None or not _intersect(tail, p, *side):
                continue
        # A thick T can leave both arms short. Only a straight continuation may
        # land on the corner made by the first arm, not an arbitrary third end.
        da, db = math.dist(side[0], cross), math.dist(side[1], cross)
        if min(da, db) < TIP_TOL:
            tip = side[0] if da < db else side[1]
            if math.dist(p, tip) > reach + EPS or not any(
                _continues_through(tail, tip, arm) for arm in walls
            ):
                continue
            cross = tip
        elif max(da, db) > math.dist(*side):
            continue
        if not blocked or not blocked((tail, _pt(*cross))):
            reach = math.dist(p, cross)
            best = _pt(*cross)
    return best


def _intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    def side(p: Point, a: Point, b: Point) -> float:
        return (p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])

    return (
        _on_wall(a, c, d)
        or _on_wall(b, c, d)
        or _on_wall(c, a, b)
        or _on_wall(d, a, b)
        or (side(a, c, d) * side(b, c, d) < 0 and side(c, a, b) * side(d, a, b) < 0)
    )


def _snap_nodes(segs: list[Segment], bounds: Point, blocked: Crossing | None) -> list[Segment]:
    """Snap each node once. A blocked move keeps the whole straight run at its own offset."""
    neighbours: dict[Point, set[Point]] = defaultdict(set)
    for a, b in segs:
        neighbours[a].add(b)
        neighbours[b].add(a)
    # A snap must not bridge a gap or make distinct loops touch, even at a corner.
    gaps: dict[Point, list[tuple[Point, Point, Point, Point]]] = defaultdict(list)
    free = {p for p, adjacent in neighbours.items() if len(adjacent) == 1}
    for p, sides in _nearby_sides(neighbours, segs, SNAP_STEP):
        for a, b in sides:
            for q in neighbours[p]:
                if not _intersect(p, q, a, b):
                    for node in (p, q, a, b):
                        gaps[node].append((p, q, a, b))
    nodes = {p: p for p in neighbours}
    for axis in (0, 1):
        straight = [
            (a, b)
            for a, b in segs
            if abs(b[axis] - a[axis]) <= min(SNAP_TOL, math.sin(ANGLE_TOL) * math.dist(a, b))
        ]
        groups = [{p for s in group for p in s} for group in connected_components(straight)]
        # Keep the contours' oblique steps at their detected offsets beside straight walls.
        movable = nodes.keys() if blocked is None else free
        groups.extend({p} for p in movable - {p for s in straight for p in s})
        for group in groups:
            offset = round(sum(p[axis] for p in group) / len(group), ROUND)
            for v in (_snap(offset, bounds[axis]), offset):
                proposed = {p: (v, nodes[p][1]) if axis == 0 else (nodes[p][0], v) for p in group}
                if any(
                    _intersect(*(proposed.get(q, nodes[q]) for q in gap))
                    for p in group
                    for gap in gaps[p]
                ):
                    continue
                if not blocked or not any(
                    blocked((proposed[p], proposed.get(q, nodes[q])))
                    for p in group
                    for q in neighbours[p]
                ):
                    nodes.update(proposed)
                    break
    return [(nodes[a], nodes[b]) for a, b in segs]


def _clip(seg: Segment, width: float, height: float) -> Segment | None:
    """Liang-Barsky clip to [0, width] x [0, height]."""
    (x0, y0), (x1, y1) = seg
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0), (dx, width - x0), (-dy, y0), (dy, height - y0)):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return None
    return _pt(x0 + t0 * dx, y0 + t0 * dy), _pt(x0 + t1 * dx, y0 + t1 * dy)


def _split_at_touching_nodes(segs: list[Segment]) -> list[Segment]:
    """Split segments where another segment's endpoint lies on their interior (T-junctions)."""
    nodes = np.array(sorted({p for s in segs for p in s}), dtype=float)
    result: list[Segment] = []
    for a, b in segs:
        ax, ay = a
        dx, dy = b[0] - ax, b[1] - ay
        length2 = dx * dx + dy * dy
        t = ((nodes[:, 0] - ax) * dx + (nodes[:, 1] - ay) * dy) / length2
        dist = np.abs((nodes[:, 0] - ax) * dy - (nodes[:, 1] - ay) * dx) / math.sqrt(length2)
        on = (dist < 1e-4) & (t > 1e-6) & (t < 1 - 1e-6)
        cuts = sorted(zip(t[on], nodes[on], strict=False), key=lambda c: c[0])
        chain = [a, *[_pt(float(p[0]), float(p[1])) for _, p in cuts], b]
        result.extend(zip(chain, chain[1:], strict=False))
    return result


def _trace(edges: set[frozenset[Point]]) -> list[Polyline]:
    adj: dict[Point, list[Point]] = defaultdict(list)
    for e in edges:
        a, b = tuple(e)
        adj[a].append(b)
        adj[b].append(a)
    seen: set[frozenset[Point]] = set()

    def walk(start: Point, nxt: Point) -> Polyline:
        line = [start]
        prev, cur = start, nxt
        seen.add(frozenset((prev, cur)))
        line.append(cur)
        while len(adj[cur]) == 2 and cur != start:
            step = next(p for p in adj[cur] if frozenset((cur, p)) not in seen)
            seen.add(frozenset((cur, step)))
            prev, cur = cur, step
            line.append(cur)
        return line

    lines = []
    for node in sorted(adj):
        if len(adj[node]) == 2:
            continue
        for nxt in sorted(adj[node]):
            if frozenset((node, nxt)) not in seen:
                lines.append(walk(node, nxt))
    for e in sorted(edges, key=sorted):
        if e not in seen:
            a, b = sorted(e)
            lines.append(walk(a, b))
    return lines


def clean_walls(
    segments: Sequence[Segment | WallBand],
    width: float,
    height: float,
    blocked: Crossing | None = None,
) -> tuple[list[Polyline], list[Polyline]]:
    """Return (structural walls, object outlines) as polylines in grid units.

    Split joined walls at junctions before snapping so all arms of a T share one node.
    """
    merged, reach = merge_collinear(segments, blocked)
    joined = _join_ends(merged, reach, blocked)
    clipped = [c for s in joined if (c := _clip(s, width, height)) is not None and c[0] != c[1]]
    split = _split_at_touching_nodes(clipped)
    snapped = _snap_nodes(split, (width, height), blocked)
    edges = {frozenset((a, b)) for a, b in snapped if a != b}
    if not edges:
        return [], []
    lines = _trace(edges)
    structural: list[Polyline] = []
    outlines: list[Polyline] = []
    for group in connected_components(lines):
        # Only a single unbranched loop: .scratch/detection-quality/research/autowall-review.md §5.2
        line = group[0]
        if len(group) != 1 or line[0] != line[-1]:
            structural.extend(group)
            continue
        xs, ys = zip(*line, strict=True)
        span = max(max(xs) - min(xs), max(ys) - min(ys))
        (outlines if span <= OBJECT_MAX_SPAN else structural).append(line)
    return structural, outlines
