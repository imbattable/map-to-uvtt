"""Exact free-space enclosure and passage probes for benchmark evaluation.

Uses an exact vertical trapezoidal decomposition of the 2D complement of
structural walls and closed portal bounds, so arbitrarily small gaps are
preserved without coarse rasterisation or scoring tolerances.
"""

import bisect
import heapq
import math
from collections import deque
from dataclasses import dataclass
from typing import Any, Literal

from scripts.benchmark.geometry import (
    EPS as _EPS,
)
from scripts.benchmark.geometry import (
    VALID_PORTAL_STATES as _VALID_PORTAL_STATES,
)
from scripts.benchmark.geometry import (
    BlockerKind,
    Point,
    PortalState,
    iter_blocking_segments,
    project_point_to_segment,
)
from scripts.benchmark.geometry import (
    cross as _cross,
)
from scripts.benchmark.geometry import (
    parse_point as _parse_point,
)
from scripts.benchmark.geometry import (
    segment_intersection as _segments_intersect,
)

EnclosureExpected = Literal["sealed", "reachable"]

_VALID_ENCLOSURE_EXPECTED = frozenset({"sealed", "reachable"})


@dataclass(frozen=True)
class EnclosureProbe:
    id: str
    case: str
    kind: Literal["enclosure"]
    start: Point
    end: Point
    expected: EnclosureExpected
    portals: PortalState
    note: str = ""

    def definition_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "from": [self.start[0], self.start[1]],
            "to": [self.end[0], self.end[1]],
            "expected": self.expected,
            "portals": self.portals,
        }


def parse_enclosure_probe(
    raw: dict[str, Any],
    probe_id: str,
    case_id: str,
    note: str,
) -> EnclosureProbe:
    start = _parse_point(raw.get("from"), f"probe {probe_id!r} 'from'")
    end = _parse_point(raw.get("to"), f"probe {probe_id!r} 'to'")
    if math.dist(start, end) <= _EPS:
        raise ValueError(f"Invalid enclosure probe {probe_id!r}: zero-length route.")

    expected = raw.get("expected")
    if expected not in _VALID_ENCLOSURE_EXPECTED:
        raise ValueError(
            f"Invalid expected outcome for probe {probe_id!r}: {expected!r} "
            "(expected 'sealed' or 'reachable')."
        )

    portals = raw.get("portals")
    if portals not in _VALID_PORTAL_STATES:
        raise ValueError(
            f"Invalid portals state for probe {probe_id!r}: {portals!r} "
            "(expected 'closed', 'open' or 'default')."
        )

    return EnclosureProbe(
        id=probe_id,
        case=case_id,
        kind="enclosure",
        start=start,
        end=end,
        expected=expected,
        portals=portals,
        note=note,
    )


@dataclass(frozen=True)
class _Blocker:
    a: Point
    b: Point
    kind: BlockerKind
    orig_a: Point
    orig_b: Point


@dataclass(frozen=True)
class _NonVertSeg:
    ix0: int
    ix1: int
    x0: float
    y0: float
    x1: float
    y1: float
    blocker: _Blocker

    def y_at(self, x: float) -> float:
        t = (x - self.x0) / (self.x1 - self.x0)
        return self.y0 + t * (self.y1 - self.y0)


@dataclass(frozen=True)
class _VertSeg:
    ix: int
    x: float
    y_lo: float
    y_hi: float
    blocker: _Blocker


@dataclass
class _Trapezoid:
    tid: int
    slab: int
    bot_seg: _NonVertSeg | None
    top_seg: _NonVertSeg | None
    left_lo: float
    left_hi: float
    right_lo: float
    right_hi: float
    center: Point


def _point_to_segment_dist(pt: Point, a: Point, b: Point) -> tuple[float, Point]:
    proj = project_point_to_segment(pt, a, b)
    return (math.dist(pt, proj), proj)


def _collect_blockers(
    structural_walls: list[list[Point]],
    portals: list[dict[str, Any]],
    portal_state: PortalState,
) -> list[_Blocker]:
    return [
        _Blocker(pa, pb, kind, pa, pb)
        for pa, pb, kind in iter_blocking_segments(structural_walls, portals, portal_state)
    ]


def _split_blockers(blockers: list[_Blocker]) -> list[_Blocker]:
    """Split all blocking segments at pairwise intersections so interiors never cross."""
    n = len(blockers)
    if n <= 1:
        return list(blockers)

    splits: list[list[float]] = [[0.0, 1.0] for _ in range(n)]
    aabbs = [
        (
            min(b.a[0], b.b[0]),
            max(b.a[0], b.b[0]),
            min(b.a[1], b.b[1]),
            max(b.a[1], b.b[1]),
        )
        for b in blockers
    ]

    for i in range(n):
        bi = blockers[i]
        ix0, ix1, iy0, iy1 = aabbs[i]
        rx, ry = bi.b[0] - bi.a[0], bi.b[1] - bi.a[1]
        r_len_sq = rx * rx + ry * ry
        for j in range(i + 1, n):
            jx0, jx1, jy0, jy1 = aabbs[j]
            if ix1 < jx0 - _EPS or jx1 < ix0 - _EPS or iy1 < jy0 - _EPS or jy1 < iy0 - _EPS:
                continue
            bj = blockers[j]
            sx, sy = bj.b[0] - bj.a[0], bj.b[1] - bj.a[1]
            rxs = _cross(rx, ry, sx, sy)
            qpx, qpy = bj.a[0] - bi.a[0], bj.a[1] - bi.a[1]

            if abs(rxs) > _EPS:
                t = _cross(qpx, qpy, sx, sy) / rxs
                u = _cross(qpx, qpy, rx, ry) / rxs
                if -_EPS <= t <= 1.0 + _EPS and -_EPS <= u <= 1.0 + _EPS:
                    tc = min(1.0, max(0.0, t))
                    uc = min(1.0, max(0.0, u))
                    if _EPS < tc < 1.0 - _EPS:
                        splits[i].append(tc)
                    if _EPS < uc < 1.0 - _EPS:
                        splits[j].append(uc)
            else:
                if r_len_sq <= _EPS:
                    continue
                perp = abs(_cross(qpx, qpy, rx, ry)) / math.sqrt(r_len_sq)
                if perp > _EPS:
                    continue
                for pt in (bj.a, bj.b):
                    t = ((pt[0] - bi.a[0]) * rx + (pt[1] - bi.a[1]) * ry) / r_len_sq
                    if _EPS < t < 1.0 - _EPS:
                        splits[i].append(t)
                s_len_sq = sx * sx + sy * sy
                if s_len_sq > _EPS:
                    for pt in (bi.a, bi.b):
                        u = ((pt[0] - bj.a[0]) * sx + (pt[1] - bj.a[1]) * sy) / s_len_sq
                        if _EPS < u < 1.0 - _EPS:
                            splits[j].append(u)

    result: list[_Blocker] = []
    for bi, ts in zip(blockers, splits, strict=True):
        ts.sort()
        uniq: list[float] = [ts[0]]
        for t in ts[1:]:
            if t - uniq[-1] > _EPS:
                uniq.append(t)
        rx, ry = bi.b[0] - bi.a[0], bi.b[1] - bi.a[1]
        for t0, t1 in zip(uniq, uniq[1:], strict=False):
            p0 = (bi.a[0] + t0 * rx, bi.a[1] + t0 * ry)
            p1 = (bi.a[0] + t1 * rx, bi.a[1] + t1 * ry)
            if math.dist(p0, p1) > _EPS:
                result.append(_Blocker(p0, p1, bi.kind, bi.orig_a, bi.orig_b))
    return result


def _merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged: list[tuple[float, float]] = [ordered[0]]
    for lo, hi in ordered[1:]:
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi + _EPS:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        else:
            merged.append((lo, hi))
    return merged


def _subtract_intervals(
    lo: float, hi: float, blocked: list[tuple[float, float]]
) -> list[tuple[float, float]]:
    free: list[tuple[float, float]] = []
    cur = lo
    for b_lo, b_hi in blocked:
        if b_hi <= cur + _EPS:
            continue
        if b_lo >= hi - _EPS:
            break
        if b_lo > cur + _EPS:
            free.append((cur, b_lo))
        cur = max(cur, b_hi)
    if cur < hi - _EPS:
        free.append((cur, hi))
    return free


def _pick_y(lo: float, hi: float, y_min: float, y_max: float, pad: float) -> float:
    lo_inf = math.isinf(lo)
    hi_inf = math.isinf(hi)
    if not lo_inf and not hi_inf:
        return 0.5 * (lo + hi)
    if lo_inf and not hi_inf:
        return min(y_min - 0.5 * pad, hi - 0.5 * pad)
    if not lo_inf and hi_inf:
        return max(y_max + 0.5 * pad, lo + 0.5 * pad)
    return 0.5 * (y_min + y_max)


def _snap_x_index(x: float, xs: list[float]) -> int:
    idx = bisect.bisect_left(xs, x)
    if idx == 0:
        return 0
    if idx == len(xs):
        return len(xs) - 1
    return idx if abs(xs[idx] - x) < abs(xs[idx - 1] - x) else idx - 1


def _shortcut_path(path: list[Point], blockers: list[_Blocker]) -> list[Point]:
    """Remove unnecessary bends while verifying every remaining step is blocker-free."""
    if len(path) <= 2:
        return path
    short: list[Point] = [path[0]]
    cur = 0
    last = len(path) - 1
    while cur < last:
        best = cur + 1
        for cand in range(last, cur + 1, -1):
            p, q = path[cur], path[cand]
            if not any(_segments_intersect(p, q, b.a, b.b) is not None for b in blockers):
                best = cand
                break
        short.append(path[best])
        cur = best
    return short


def _polyline_length(path: list[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(path, path[1:], strict=False))


def _best_point_on_subsegment(a: Point, b: Point, start: Point, end: Point) -> tuple[float, Point]:
    """Pick a point on segment a->b minimising dist(start, p) + dist(p, end)."""
    candidates = [a, b, (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))]
    _, proj_s = _point_to_segment_dist(start, a, b)
    _, proj_e = _point_to_segment_dist(end, a, b)
    candidates.extend([proj_s, proj_e])
    hit = _segments_intersect(start, end, a, b)
    if hit is not None:
        candidates.append(hit[1])
    best_pt = candidates[0]
    best_cost = math.inf
    for pt in candidates:
        cost = math.dist(start, pt) + math.dist(pt, end)
        if cost < best_cost:
            best_cost = cost
            best_pt = pt
    return (best_cost, best_pt)


def _find_obstruction_evidence(
    start: Point,
    end: Point,
    xs: list[float],
    slab_traps: list[list[_Trapezoid]],
    vert_by_ix: dict[int, list[_VertSeg]],
    reach_start: set[int],
    reach_end: set[int],
    blockers: list[_Blocker],
) -> tuple[Point | None, _Blocker | None]:
    best_cost = math.inf
    best_pt: Point | None = None
    best_blocker: _Blocker | None = None

    for slab_idx, traps in enumerate(slab_traps):
        x0, x1 = xs[slab_idx], xs[slab_idx + 1]
        for idx in range(len(traps) - 1):
            t_bot = traps[idx]
            t_top = traps[idx + 1]
            if (t_bot.tid in reach_start and t_top.tid in reach_end) or (
                t_bot.tid in reach_end and t_top.tid in reach_start
            ):
                seg = t_bot.top_seg
                if seg is None:
                    continue
                sub_a = (x0, seg.y_at(x0))
                sub_b = (x1, seg.y_at(x1))
                cost, pt = _best_point_on_subsegment(sub_a, sub_b, start, end)
                if cost < best_cost:
                    best_cost = cost
                    best_pt = pt
                    best_blocker = seg.blocker

    for ix, vsegs in vert_by_ix.items():
        if ix <= 0 or ix >= len(xs) - 1:
            continue
        left_traps = slab_traps[ix - 1]
        right_traps = slab_traps[ix]
        for vseg in vsegs:
            left_s = [
                t
                for t in left_traps
                if t.tid in reach_start
                and min(t.right_hi, vseg.y_hi) - max(t.right_lo, vseg.y_lo) > _EPS
            ]
            right_e = [
                t
                for t in right_traps
                if t.tid in reach_end
                and min(t.left_hi, vseg.y_hi) - max(t.left_lo, vseg.y_lo) > _EPS
            ]
            left_e = [
                t
                for t in left_traps
                if t.tid in reach_end
                and min(t.right_hi, vseg.y_hi) - max(t.right_lo, vseg.y_lo) > _EPS
            ]
            right_s = [
                t
                for t in right_traps
                if t.tid in reach_start
                and min(t.left_hi, vseg.y_hi) - max(t.left_lo, vseg.y_lo) > _EPS
            ]
            for pairs in ((left_s, right_e), (left_e, right_s)):
                for tl in pairs[0]:
                    for tr in pairs[1]:
                        ov_lo = max(tl.right_lo, tr.left_lo, vseg.y_lo)
                        ov_hi = min(tl.right_hi, tr.left_hi, vseg.y_hi)
                        if ov_hi - ov_lo > _EPS:
                            cost, pt = _best_point_on_subsegment(
                                (vseg.x, ov_lo), (vseg.x, ov_hi), start, end
                            )
                            if cost < best_cost:
                                best_cost = cost
                                best_pt = pt
                                best_blocker = vseg.blocker

    if best_blocker is not None:
        return (best_pt, best_blocker)

    best_t = math.inf
    for b in blockers:
        hit = _segments_intersect(start, end, b.a, b.b)
        if hit is not None and hit[0] < best_t:
            best_t = hit[0]
            best_pt = hit[1]
            best_blocker = b
    return (best_pt, best_blocker)


def _solve_free_space_route(
    start: Point,
    end: Point,
    blockers: list[_Blocker],
) -> tuple[list[Point] | None, Point | None, _Blocker | None]:
    """Return (witness_path, obstruction_point, obstruction_blocker)."""
    if not blockers:
        return ([start, end], None, None)

    for pt in (start, end):
        for b in blockers:
            dist, proj = _point_to_segment_dist(pt, b.a, b.b)
            if dist <= _EPS:
                return (None, proj, b)

    if not any(_segments_intersect(start, end, b.a, b.b) is not None for b in blockers):
        return ([start, end], None, None)

    elem_blockers = _split_blockers(blockers)

    raw_xs = [start[0], end[0]]
    raw_ys = [start[1], end[1]]
    for b in elem_blockers:
        raw_xs.extend([b.a[0], b.b[0]])
        raw_ys.extend([b.a[1], b.b[1]])

    raw_xs.sort()
    core_xs: list[float] = [raw_xs[0]]
    for x in raw_xs[1:]:
        if x - core_xs[-1] > _EPS:
            core_xs.append(x)

    y_min, y_max = min(raw_ys), max(raw_ys)
    pad = max(1.0, 0.05 * max(core_xs[-1] - core_xs[0], y_max - y_min))
    xs = [core_xs[0] - pad, *core_xs, core_xs[-1] + pad]
    num_slabs = len(xs) - 1

    non_vert: list[_NonVertSeg] = []
    vert_by_ix: dict[int, list[_VertSeg]] = {}
    for b in elem_blockers:
        ix_a = _snap_x_index(b.a[0], xs)
        ix_b = _snap_x_index(b.b[0], xs)
        if ix_a == ix_b:
            x_val = xs[ix_a]
            y_lo, y_hi = min(b.a[1], b.b[1]), max(b.a[1], b.b[1])
            vert_by_ix.setdefault(ix_a, []).append(_VertSeg(ix_a, x_val, y_lo, y_hi, b))
        else:
            if ix_a < ix_b:
                non_vert.append(_NonVertSeg(ix_a, ix_b, xs[ix_a], b.a[1], xs[ix_b], b.b[1], b))
            else:
                non_vert.append(_NonVertSeg(ix_b, ix_a, xs[ix_b], b.b[1], xs[ix_a], b.a[1], b))

    starts_at: list[list[_NonVertSeg]] = [[] for _ in range(len(xs))]
    ends_at: list[list[_NonVertSeg]] = [[] for _ in range(len(xs))]
    for seg in non_vert:
        starts_at[seg.ix0].append(seg)
        ends_at[seg.ix1].append(seg)

    slab_traps: list[list[_Trapezoid]] = []
    traps_by_id: list[_Trapezoid] = []
    active: list[_NonVertSeg] = []

    for slab_idx in range(num_slabs):
        if ends_at[slab_idx]:
            ended = set(ends_at[slab_idx])
            active = [s for s in active if s not in ended]
        if starts_at[slab_idx]:
            active.extend(starts_at[slab_idx])

        x0, x1 = xs[slab_idx], xs[slab_idx + 1]
        x_mid = 0.5 * (x0 + x1)
        ordered = sorted(active, key=lambda s: s.y_at(x_mid))

        deduped: list[_NonVertSeg] = []
        for seg in ordered:
            if not deduped or abs(seg.y_at(x_mid) - deduped[-1].y_at(x_mid)) > _EPS:
                deduped.append(seg)

        bounds: list[_NonVertSeg | None] = [None, *deduped, None]
        current_traps: list[_Trapezoid] = []
        for bot, top in zip(bounds, bounds[1:], strict=False):
            l_lo = -math.inf if bot is None else bot.y_at(x0)
            l_hi = math.inf if top is None else top.y_at(x0)
            r_lo = -math.inf if bot is None else bot.y_at(x1)
            r_hi = math.inf if top is None else top.y_at(x1)
            m_lo = -math.inf if bot is None else bot.y_at(x_mid)
            m_hi = math.inf if top is None else top.y_at(x_mid)
            cy = _pick_y(m_lo, m_hi, y_min, y_max, pad)
            tid = len(traps_by_id)
            trap = _Trapezoid(tid, slab_idx, bot, top, l_lo, l_hi, r_lo, r_hi, (x_mid, cy))
            traps_by_id.append(trap)
            current_traps.append(trap)
        slab_traps.append(current_traps)

    num_traps = len(traps_by_id)
    node_pts: list[Point] = [t.center for t in traps_by_id]
    adj: list[list[tuple[int, float]]] = [[] for _ in range(num_traps)]
    trap_adj: list[list[int]] = [[] for _ in range(num_traps)]

    def _add_node(pt: Point) -> int:
        nid = len(node_pts)
        node_pts.append(pt)
        adj.append([])
        return nid

    def _add_edge(u: int, v: int) -> None:
        w = math.dist(node_pts[u], node_pts[v])
        adj[u].append((v, w))
        adj[v].append((u, w))

    for ix in range(1, len(xs) - 1):
        left_traps = slab_traps[ix - 1]
        right_traps = slab_traps[ix]
        v_blocked = _merge_intervals([(v.y_lo, v.y_hi) for v in vert_by_ix.get(ix, ())])

        li, ri = 0, 0
        while li < len(left_traps) and ri < len(right_traps):
            tl = left_traps[li]
            tr = right_traps[ri]
            if tl.right_hi - tl.right_lo <= _EPS:
                li += 1
                continue
            if tr.left_hi - tr.left_lo <= _EPS:
                ri += 1
                continue

            ov_lo = max(tl.right_lo, tr.left_lo)
            ov_hi = min(tl.right_hi, tr.left_hi)
            if ov_hi - ov_lo > _EPS:
                for f_lo, f_hi in _subtract_intervals(ov_lo, ov_hi, v_blocked):
                    py = _pick_y(f_lo, f_hi, y_min, y_max, pad)
                    pid = _add_node((xs[ix], py))
                    _add_edge(tl.tid, pid)
                    _add_edge(tr.tid, pid)
                    trap_adj[tl.tid].append(tr.tid)
                    trap_adj[tr.tid].append(tl.tid)

            if tl.right_hi < tr.left_hi - _EPS:
                li += 1
            elif tr.left_hi < tl.right_hi - _EPS:
                ri += 1
            else:
                li += 1
                ri += 1

    def _attach_endpoint(pt: Point) -> tuple[int, list[int]]:
        nid = _add_node(pt)
        ix = _snap_x_index(pt[0], xs)
        tids: list[int] = []
        if ix > 0:
            for t in slab_traps[ix - 1]:
                if t.right_lo + _EPS < pt[1] < t.right_hi - _EPS:
                    _add_edge(nid, t.tid)
                    tids.append(t.tid)
                    break
        if ix < num_slabs:
            for t in slab_traps[ix]:
                if t.left_lo + _EPS < pt[1] < t.left_hi - _EPS:
                    _add_edge(nid, t.tid)
                    tids.append(t.tid)
                    break
        return (nid, tids)

    start_nid, start_tids = _attach_endpoint(start)
    end_nid, end_tids = _attach_endpoint(end)

    dist_map: list[float] = [math.inf] * len(node_pts)
    prev_map: list[int] = [-1] * len(node_pts)
    dist_map[start_nid] = 0.0
    heap: list[tuple[float, int]] = [(0.0, start_nid)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist_map[u]:
            continue
        if u == end_nid:
            break
        for v, w in adj[u]:
            nd = d + w
            if nd < dist_map[v]:
                dist_map[v] = nd
                prev_map[v] = u
                heapq.heappush(heap, (nd, v))

    if math.isfinite(dist_map[end_nid]):
        raw_path: list[Point] = []
        cur = end_nid
        while cur != -1:
            raw_path.append(node_pts[cur])
            cur = prev_map[cur]
        raw_path.reverse()
        return (_shortcut_path(raw_path, blockers), None, None)

    def _bfs_traps(seeds: list[int]) -> set[int]:
        seen = set(seeds)
        q = deque(seeds)
        while q:
            u = q.popleft()
            for v in trap_adj[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        return seen

    reach_start = _bfs_traps(start_tids)
    reach_end = _bfs_traps(end_tids)
    obs_pt, obs_blocker = _find_obstruction_evidence(
        start, end, xs, slab_traps, vert_by_ix, reach_start, reach_end, blockers
    )
    return (None, obs_pt, obs_blocker)


def evaluate_enclosure_probe(
    probe: EnclosureProbe,
    structural_walls: list[list[Point]],
    portals: list[dict[str, Any]],
) -> dict[str, Any]:
    blockers = _collect_blockers(structural_walls, portals, probe.portals)
    witness, obs_pt, obs_blocker = _solve_free_space_route(probe.start, probe.end, blockers)

    actual: EnclosureExpected = "reachable" if witness is not None else "sealed"
    passed = actual == probe.expected
    direct_dist = math.dist(probe.start, probe.end)

    evidence: dict[str, Any] = {
        "witness_path": [[p[0], p[1]] for p in witness] if witness is not None else None,
        "path_length": _polyline_length(witness) if witness is not None else None,
        "direct_distance": direct_dist,
        "obstruction_point": [obs_pt[0], obs_pt[1]] if obs_pt is not None else None,
        "obstruction_segment": (
            [
                [obs_blocker.orig_a[0], obs_blocker.orig_a[1]],
                [obs_blocker.orig_b[0], obs_blocker.orig_b[1]],
            ]
            if obs_blocker is not None
            else None
        ),
        "obstruction_kind": obs_blocker.kind if obs_blocker is not None else None,
        "obstruction_distance": (math.dist(probe.start, obs_pt) if obs_pt is not None else None),
    }

    if passed:
        summary = (
            "enclosure sealed as expected" if actual == "sealed" else "route reachable as expected"
        )
    elif probe.expected == "sealed":
        length = evidence["path_length"]
        summary = f"enclosure leak: expected sealed, token can escape (path {length:.2f} grid)"
    else:
        if obs_pt is not None and obs_blocker is not None:
            kind_label = "portal" if obs_blocker.kind == "portal" else "structural wall"
            obs_dist = evidence["obstruction_distance"]
            summary = (
                f"blocked route: expected reachable, obstructed by {kind_label} "
                f"at ({obs_pt[0]:.2f}, {obs_pt[1]:.2f}) ({obs_dist:.2f} grid from start)"
            )
        else:
            summary = "blocked route: expected reachable, no free-space path found"

    return {
        **probe.definition_dict(),
        "actual": actual,
        "passed": passed,
        "summary": summary,
        "evidence": evidence,
    }
