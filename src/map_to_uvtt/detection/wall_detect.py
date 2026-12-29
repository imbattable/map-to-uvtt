"""Wall detection: the two wall strategies and the automatic choice between them.

Ported from the detection bake-off prototype. All coordinates are in grid units.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np

from map_to_uvtt.detection.common import (
    Crossing,
    Point,
    Polyline,
    Segment,
    WallBand,
    WallStrategy,
    dist_to_segment,
    resize_to_ppg,
)


def _border(lab: np.ndarray) -> np.ndarray:
    bw = max(2, int(0.02 * min(lab.shape[:2])))
    return np.concatenate(
        [lab[:bw].reshape(-1, 3), lab[-bw:].reshape(-1, 3)]
        + [lab[:, :bw].reshape(-1, 3), lab[:, -bw:].reshape(-1, 3)]
    )


def pick_strategy(rgb: np.ndarray, ppg: float) -> WallStrategy:
    """A uniform 'void' border means the floor boundary works; otherwise use paired edges."""
    img, _ = resize_to_ppg(rgb, ppg, 24)
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32)
    border = _border(lab)
    spread = float(np.median(np.linalg.norm(border - np.median(border, 0), axis=1)))
    return "floor-boundary" if spread < 2 else "paired-edges"


INSET = 0.1  # grid fraction between the floor edge and the wall, so fog never leaks onto floor
_SUBPIXEL = 4  # sub-pixel factor so the inset is finer than a mask pixel


def _upsampled(floor: np.ndarray) -> np.ndarray:
    return np.repeat(np.repeat(floor.astype(np.uint8), _SUBPIXEL, axis=0), _SUBPIXEL, axis=1)


def _touches_mask(mask: np.ndarray, a: np.ndarray, b: np.ndarray) -> bool:
    """Whether the straight stretch a-b (mask pixels, continuous) passes over any set pixel."""
    n = max(2, int(np.abs(b - a).max()) + 1)
    p = np.floor(a + (b - a) * np.linspace(0, 1, n)[:, None]).astype(int)
    p[:, 0] = p[:, 0].clip(0, mask.shape[1] - 1)
    p[:, 1] = p[:, 1].clip(0, mask.shape[0] - 1)
    return bool(mask[p[:, 1], p[:, 0]].any())


def _simplify_off_floor(pts: np.ndarray, floor: np.ndarray, eps: float) -> list[int]:
    """Douglas-Peucker indices of a closed ring (pts[0] == pts[-1]); stretches that would cut
    across the floor are split further regardless of eps."""
    keep = {0, len(pts) - 1}
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        a, b = pts[i].astype(float), pts[j].astype(float)
        d = b - a
        norm = math.hypot(*d)
        mid = pts[i + 1 : j].astype(float)
        dist = (
            np.hypot(*(mid - a).T)
            if norm == 0
            else np.abs((mid[:, 0] - a[0]) * d[1] - (mid[:, 1] - a[1]) * d[0]) / norm
        )
        farthest = int(np.argmax(dist))
        if dist[farthest] > eps or _touches_mask(floor, a + 0.5, b + 0.5):
            m = i + 1 + farthest
            keep.add(m)
            stack += [(i, m), (m, j)]
    return sorted(keep)


def _thin_partition_ridge(
    padded: np.ndarray, ring: np.ndarray, kernel: np.ndarray, min_span: int
) -> np.ndarray:
    """Centreline ridge for narrow non-floor partitions that dilation would otherwise bridge."""
    non_floor = (1 - padded).astype(np.uint8)
    open_void = cv2.dilate((1 - ring).astype(np.uint8), kernel)
    thin_void = (non_floor > 0) & (open_void == 0)
    if not thin_void.any():
        return np.zeros_like(thin_void)
    # Ignore tiny staircase notches on rough boundaries; keep only elongated partitions.
    n, tv_ids, stats, _ = cv2.connectedComponentsWithStats(
        thin_void.astype(np.uint8), connectivity=8
    )
    keep_tv = np.maximum(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT]) >= min_span
    keep_tv[0] = False
    if not keep_tv.any():
        return np.zeros_like(thin_void)
    real_tv = keep_tv[tv_ids]
    dt = cv2.distanceTransform(non_floor, cv2.DIST_L2, 5)
    in_band = (non_floor > 0) & (ring > 0)
    p = np.pad(dt, 2, mode="edge")
    c = p[2:-2, 2:-2]
    ridge = np.zeros_like(real_tv)
    for dy, dx in ((0, 1), (1, 0)):
        n1 = p[2 + dy : p.shape[0] - 2 + dy, 2 + dx : p.shape[1] - 2 + dx]
        n2 = p[2 - dy : p.shape[0] - 2 - dy, 2 - dx : p.shape[1] - 2 - dx]
        n1_far = p[2 + 2 * dy : p.shape[0] - 2 + 2 * dy, 2 + 2 * dx : p.shape[1] - 2 + 2 * dx]
        n2_far = p[2 - 2 * dy : p.shape[0] - 2 - 2 * dy, 2 - 2 * dx : p.shape[1] - 2 - 2 * dx]
        odd = (c > n1) & (c > n2)
        even1 = (c > n1) & (np.abs(c - n2) < 1e-4) & (c > n2_far)
        even2 = (c > n2) & (np.abs(c - n1) < 1e-4) & (c > n1_far)
        ridge |= in_band & (odd | even1 | even2)
    n_ridge, ridge_ids_raw = cv2.connectedComponents(ridge.astype(np.uint8), connectivity=8)
    ridge_ids = np.asarray(ridge_ids_raw, dtype=np.int32)
    keep_ridge = np.zeros(n_ridge, dtype=bool)
    keep_ridge[ridge_ids[real_tv & ridge]] = True
    keep_ridge[0] = False
    return keep_ridge[ridge_ids]


def _face_runs(points: np.ndarray, scale: int) -> tuple[np.ndarray, list[tuple[int, int, int]]]:
    """Return a rotated ring and (start, end, constant axis) for each supported face."""
    delta = np.diff(points, axis=0)
    span = np.abs(delta).max(axis=1)
    drift = np.abs(delta).min(axis=1)
    anchors = np.flatnonzero(
        (span >= 0.65 * scale) & (drift <= np.minimum(0.26 * scale, 0.28 * span))
    )
    if len(anchors) < 4 or span[anchors].sum() < 0.75 * span.sum():
        return points, []

    # A ring can start in the middle of a dent. Start at a change of direction.
    directions = np.argmax(np.abs(delta), axis=1)
    turns = [i for i, a in enumerate(anchors) if directions[a] != directions[anchors[i - 1]]]
    if len(turns) < 4:
        return points, []
    anchors = np.roll(anchors, -turns[0])
    start = int(anchors[0])
    ring = np.roll(points[:-1], -start, axis=0)
    ring = np.vstack([ring, ring[:1]])
    runs: list[tuple[int, int, int]] = []
    noisy = False
    for index in anchors:
        i = (int(index) - start) % len(delta)
        axis = 1 - int(directions[index])
        if runs and runs[-1][2] == axis:
            first = runs[-1][0]
            face = ring[first : i + 2]
            steps = np.diff(face[:, 1 - axis])
            # Two sustained parallel offsets are a real ledge, not a local dent.
            last = runs[-1][1]
            previous = ring[last - 1 : last + 1, axis]
            current = ring[i : i + 2, axis]
            separation = max(min(previous), min(current)) - min(max(previous), max(current))
            sustained = min(abs(steps[last - first - 1]), abs(steps[-1])) >= scale
            if (
                not (sustained and separation > INSET * scale)
                and np.ptp(face[:, axis]) <= 0.32 * scale
                and min(steps) * max(steps) >= 0
            ):
                noisy |= i > runs[-1][1]
                runs[-1] = first, i + 1, axis
                continue
        runs.append((i, i + 1, axis))

    # Door shadows can leave only short pieces of a corridor side between
    # two longer runs. Require a straight remnant for a step in the same wall.
    sides = []
    for run, following in zip(runs, runs[1:], strict=False):
        sides.append(run)
        first, last, axis = run
        end, after, other = following
        gap = ring[last : end + 1]
        across = gap[:, 1 - axis]
        # A shadow reverses the contour locally. A rounded corner does not.
        if np.ptp(across) > abs(across[-1] - across[0]) + 0.1 * scale:
            noisy = True
        if axis != other or end - last < 2:
            continue
        same_direction = (ring[last, 1 - axis] - ring[first, 1 - axis]) * (
            ring[after, 1 - axis] - ring[end, 1 - axis]
        ) >= 0
        if same_direction and not np.any(
            (abs(np.diff(across)) < 0.05 * scale) & (abs(np.diff(gap[:, axis])) > 0.4 * scale)
        ):
            continue
        if abs(across[0] - across[1]) > 0.32 * scale:
            last += 1
        if abs(across[-1] - across[-2]) > 0.32 * scale:
            end -= 1
        side = ring[last : end + 1]
        if (
            np.ptp(side[:, 1 - axis]) <= 0.32 * scale
            and abs(side[-1, axis] - side[0, axis]) >= 0.65 * scale
        ):
            sides.append((last, end, 1 - axis))
            noisy |= not same_direction
    runs = [*sides, runs[-1]]
    return ring, runs if noisy else []


def _room_faces(points: np.ndarray, floor: np.ndarray, scale: int) -> np.ndarray:
    """Fit straight runs of a rectilinear perimeter, not individual noisy turns."""
    ring, runs = _face_runs(points, scale)
    if not runs:
        return points
    fitted = ring.copy()
    keep = np.ones(len(ring), dtype=bool)
    for i, (first, last, axis) in enumerate(runs):
        face = ring[first : last + 1]
        outward = (face[-1, 1 - axis] - face[0, 1 - axis]) * (2 * axis - 1)
        a, b = fitted[[first, last]]
        outer = max(face[:, axis]) if outward > 0 else min(face[:, axis])
        centre = (
            round(float(np.median(face[:, axis])))
            if len(face) > 3
            else round((float(min(face[:, axis])) + max(face[:, axis])) / 2)
        )
        # Test the ends up to the adjacent face, not just up to the bevel.
        previous = fitted[runs[i - 1][1]]
        following = ring[runs[(i + 1) % len(runs)][0]]
        extend = np.array([previous[1 - axis], following[1 - axis]])
        along = face[[0, -1], 1 - axis]
        extend = np.where(abs(extend - along) <= 0.55 * scale, extend, along)
        for offset in (centre, outer, centre + int(np.sign(outward)) * round(INSET * scale)):
            a[axis] = b[axis] = offset
            lo, hi = a.copy(), b.copy()
            lo[1 - axis], hi[1 - axis] = np.where(
                (extend - along) * (along - along[::-1]) > 0, extend, along
            )
            if _touches_mask(floor, lo + 0.5, hi + 0.5):
                continue
            fitted[first] = a
            fitted[last] = b
            keep[first + 1 : last] = False
            break
        else:
            # The actual corner may stop short of a noisy bevel. Keep a
            # short face level if its own span is clear; recheck the ring below.
            if last == first + 1:
                a[axis] = b[axis] = outer
                if not _touches_mask(floor, a + 0.5, b + 0.5):
                    fitted[first], fitted[last] = a, b
    if runs[-1][1] == len(ring) - 1:
        axis = runs[-1][2]
        fitted[0, axis] = fitted[-1, axis]
    fitted[-1] = fitted[0]
    for (_, last, axis), (first, _, other) in zip(runs, runs[1:] + runs[:1], strict=True):
        first = first or len(ring) - 1
        if first == last or axis == other:
            continue
        corner = fitted[last].copy()
        corner[other] = fitted[first, other]
        gap = fitted[last : first + 1]
        # The endpoints of a diagonal can both lie on the proposed square.
        # Its middle distinguishes a chamfer from a small bevel.
        midpoints = (gap[:-1] + gap[1:]) / 2
        distance = np.abs(np.vstack([gap, midpoints]) - corner)
        if distance.max() > 2 * scale or distance.min(axis=1).max() > 0.30 * scale:
            continue
        if any(_touches_mask(floor, corner + 0.5, p + 0.5) for p in gap[[0, -1]]):
            continue
        fitted[last] = corner
        keep[last + 1 : first + 1] = False
        if first == len(ring) - 1:
            fitted[0] = corner
            keep[last] = False
    result = fitted[:-1][keep[:-1]]
    closed = np.vstack([result, result[:1]])
    if any(
        _touches_mask(floor, a + 0.5, b + 0.5) for a, b in zip(closed, closed[1:], strict=False)
    ):
        return points
    return closed


def floor_mask_walls(floor: np.ndarray, work_ppg: int, *, fit_faces: bool = False) -> list[Segment]:
    """Walls hugging the floor mask from outside, never lying on it."""
    fine_ppg = _SUBPIXEL * work_ppg
    fine_floor = _upsampled(floor)
    inset_px = max(1, round(INSET * fine_ppg))
    # Let the ring run outside the battlemat until clipping; the map edge may be floor.
    fine_floor = np.pad(fine_floor, inset_px)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2 * inset_px + 1, 2 * inset_px + 1))
    ring = np.asarray(cv2.dilate(fine_floor, kernel))
    ridge = _thin_partition_ridge(fine_floor, ring, kernel, round(0.5 * fine_ppg))
    ring[ridge] = 0
    contours, _ = cv2.findContours(ring, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    on_floor = fine_floor.astype(bool)
    segs: list[Segment] = []
    for c in contours:
        if cv2.arcLength(c, True) < 2 * fine_ppg:
            continue
        ring_pts = c[:, 0, :]
        ring_pts = np.vstack([ring_pts, ring_pts[:1]])
        idx = _simplify_off_floor(ring_pts, on_floor, 0.1 * fine_ppg)
        perimeter = ring_pts[idx]
        if fit_faces and np.ptp(perimeter, axis=0).max() > 2 * fine_ppg:
            perimeter = _room_faces(perimeter, on_floor, fine_ppg)
        coords = (perimeter - inset_px).tolist()
        pts = [(round((x + 0.5) / fine_ppg, 6), round((y + 0.5) / fine_ppg, 6)) for x, y in coords]
        segs += [(a, b) for a, b in zip(pts, pts[1:], strict=False) if a != b]
    return segs


def _without_printed_numbers(img: np.ndarray, ppg: int) -> np.ndarray:
    """Keep blur from welding isolated printed glyphs to walls on white plans."""
    paper = np.min(img, axis=2) >= 245
    if paper[::4, ::4].mean() <= 0.5:
        return img
    count, components, stats, _ = cv2.connectedComponentsWithStats((~paper).astype(np.uint8))
    ids = np.asarray(components, dtype=np.int32)
    width, height = stats[:, 2], stats[:, 3]
    small = (width <= ppg * 0.55) & (height <= ppg * 0.6)
    glyph = small & (height >= 0.3 * ppg) & (width >= 0.15 * ppg)
    # Solid dashes and round pillars are not printed characters.
    glyph &= stats[:, 4] < 0.8 * width * height
    dark_ink = (np.max(img, axis=2) < 100) & (np.ptp(img, axis=2) < 16)
    glyph &= np.bincount(ids[dark_ink], minlength=count) >= stats[:, 4] * 0.25
    if glyph.sum() < 3:
        return img
    result = img.copy()
    result[glyph[ids]] = 255
    return result


def _floor_features(
    rgb: np.ndarray, ppg: float
) -> tuple[np.ndarray, int, np.ndarray, np.ndarray, float]:
    """Walkable floor mask at work_ppg plus sharp/preblur Lab void distances and interior median."""
    img, work_ppg = resize_to_ppg(rgb, ppg, 24)
    img = _without_printed_numbers(img, work_ppg)
    lab = cv2.cvtColor(cv2.GaussianBlur(img, (0, 0), 1.5), cv2.COLOR_RGB2LAB).astype(np.float32)
    bw = max(2, int(0.02 * min(lab.shape[:2])))
    void = np.median(_border(lab), axis=0)
    dist = np.linalg.norm(lab - void, axis=2)
    # anchor on the typical interior colour, not Otsu: bright wall-tops and objects skew a split
    inner = dist[bw * 4 : -bw * 4, bw * 4 : -bw * 4]
    if not inner.size:
        inner = dist
    samples = inner[inner > np.percentile(inner, 30)]
    med = float(np.median(samples)) if samples.size else float(inner.max())
    floor = (dist > 0.5 * med).astype(np.uint8)
    size = max(3, int(0.3 * work_ppg)) | 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
    floor = cv2.morphologyEx(
        cv2.morphologyEx(floor, cv2.MORPH_OPEN, kernel), cv2.MORPH_CLOSE, kernel
    )
    _, component_of_raw, stats, _ = cv2.connectedComponentsWithStats(floor)
    component_of = np.asarray(component_of_raw, dtype=np.int32)
    keep_floor = stats[:, cv2.CC_STAT_AREA] >= 2 * work_ppg**2
    keep_floor[0] = False
    floor = keep_floor[component_of].astype(np.uint8)
    # fill small holes (furniture, pools) but keep big ones (rock pillars inside a cave)
    _, component_of_raw, stats, _ = cv2.connectedComponentsWithStats(1 - floor)
    component_of = np.asarray(component_of_raw, dtype=np.int32)
    touches = (
        (stats[:, cv2.CC_STAT_LEFT] == 0)
        | (stats[:, cv2.CC_STAT_TOP] == 0)
        | (stats[:, cv2.CC_STAT_LEFT] + stats[:, cv2.CC_STAT_WIDTH] == floor.shape[1])
        | (stats[:, cv2.CC_STAT_TOP] + stats[:, cv2.CC_STAT_HEIGHT] == floor.shape[0])
    )
    fill = (~touches) & (stats[:, cv2.CC_STAT_AREA] < 1.5 * work_ppg**2)
    fill[0] = False
    floor[fill[component_of]] = 1
    # Trim the outer Gaussian-blur halo without breaking narrow doorways or interior holes.
    lab_raw = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32)
    dist_raw = np.linalg.norm(lab_raw - void, axis=2)
    lab_sharp = cv2.cvtColor(cv2.GaussianBlur(img, (0, 0), 0.8), cv2.COLOR_RGB2LAB).astype(
        np.float32
    )
    dist_sharp = np.linalg.norm(lab_sharp - void, axis=2)
    k_trim = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    fringe = (floor > 0) & (cv2.erode(floor, k_trim) == 0)
    floor[fringe & (dist_sharp <= 0.55 * med)] = 0
    floor = cv2.morphologyEx(
        cv2.morphologyEx(floor, cv2.MORPH_OPEN, k_trim), cv2.MORPH_CLOSE, k_trim
    )
    return floor, work_ppg, dist_sharp, dist_raw, med


@dataclass(frozen=True)
class _PartitionRun:
    centre: float
    lo: float
    hi: float
    seed_y: int = 0
    seed_x: int = 0


def _distinct_positions(positions: list[float], tol: float = 0.15) -> int:
    count = 0
    last = -math.inf
    for pos in sorted(positions):
        if pos - last > tol:
            count += 1
            last = pos
    return count


def _runs_cross(h: _PartitionRun, v: _PartitionRun, tol: float = 0.15) -> bool:
    return h.lo - tol <= v.centre <= h.hi + tol and v.lo - tol <= h.centre <= v.hi + tol


def _unit_pitch_components(runs: Sequence[_PartitionRun]) -> list[list[int]]:
    """Group runs connected by overlapping ~1-grid parallel neighbours."""
    n = len(runs)
    adj: list[list[int]] = [[] for _ in range(n)]
    for i in range(n):
        ri = runs[i]
        for j in range(i + 1, n):
            rj = runs[j]
            if (
                abs(abs(rj.centre - ri.centre) - 1.0) <= 0.15
                and min(ri.hi, rj.hi) - max(ri.lo, rj.lo) >= 0.5
            ):
                adj[i].append(j)
                adj[j].append(i)
    seen = [False] * n
    comps: list[list[int]] = []
    for i in range(n):
        if seen[i]:
            continue
        comp: list[int] = []
        stack = [i]
        seen[i] = True
        while stack:
            u = stack.pop()
            comp.append(u)
            for v in adj[u]:
                if not seen[v]:
                    seen[v] = True
                    stack.append(v)
        comps.append(comp)
    return comps


def _grid_drop_indices(
    runs: Sequence[_PartitionRun],
    perp_runs: Sequence[_PartitionRun],
    *,
    vertical: bool,
) -> set[int]:
    """Return indices of runs in unit-pitch components crossed by a perpendicular one."""
    comps = _unit_pitch_components(runs)
    perp_comps = _unit_pitch_components(perp_runs)
    drop: set[int] = set()
    for comp in comps:
        if _distinct_positions([runs[i].centre for i in comp]) < 2:
            continue
        for pcomp in perp_comps:
            if _distinct_positions([perp_runs[j].centre for j in pcomp]) < 2:
                continue
            crossings = [
                (i, j)
                for i in comp
                for j in pcomp
                if (
                    _runs_cross(perp_runs[j], runs[i])
                    if vertical
                    else _runs_cross(runs[i], perp_runs[j])
                )
            ]
            if (
                len(crossings) >= 4
                and _distinct_positions([runs[i].centre for i, _ in crossings]) >= 2
                and _distinct_positions([perp_runs[j].centre for _, j in crossings]) >= 2
            ):
                drop.update(comp)
                break
    return drop


def _filter_repeating_grid(
    h_runs: list[_PartitionRun],
    v_runs: list[_PartitionRun],
    h_evidence: Sequence[_PartitionRun] | None = None,
    v_evidence: Sequence[_PartitionRun] | None = None,
) -> tuple[list[_PartitionRun], list[_PartitionRun]]:
    """Reject repeating ~1-grid-spaced 2D printed grid networks while keeping genuine dividers."""
    h_drop = _grid_drop_indices(
        h_runs, v_runs if v_evidence is None else v_evidence, vertical=False
    )
    v_drop = _grid_drop_indices(v_runs, h_runs if h_evidence is None else h_evidence, vertical=True)
    return (
        [r for i, r in enumerate(h_runs) if i not in h_drop],
        [r for i, r in enumerate(v_runs) if i not in v_drop],
    )


def _keep_supported_runs(
    raw: list[_PartitionRun], u_ids: np.ndarray, supported: np.ndarray
) -> list[_PartitionRun]:
    """Keep runs touching void plus aligned runs bracketed between two supported wings."""
    direct = [r for r in raw if supported[u_ids[r.seed_y, r.seed_x]]]
    kept = list(direct)
    for r in raw:
        if supported[u_ids[r.seed_y, r.seed_x]]:
            continue
        wings = [w for w in direct if abs(w.centre - r.centre) <= 0.15]
        if any(w.hi <= r.lo for w in wings) and any(w.lo >= r.hi for w in wings):
            kept.append(r)
    return kept


def _walk_to_ring(
    fine_floor: np.ndarray,
    ring: np.ndarray,
    fixed: int,
    pos: int,
    step: int,
    vertical: bool,
    max_walk: int,
) -> int:
    """Walk a void-touching partition end outward across at most 2 work-px of blur to ring edge."""
    limit = fine_floor.shape[0] if vertical else fine_floor.shape[1]
    cur = pos
    # Bridge the 1-2 work-pixel blur transition between void_core (0.25*med) and floor==0.
    reached_void = False
    for _ in range(2 * _SUBPIXEL + 1):
        nxt = cur + step
        if nxt < 0 or nxt >= limit:
            break
        r, c = (nxt, fixed) if vertical else (fixed, nxt)
        cur = nxt
        if fine_floor[r, c] == 0:
            reached_void = True
            break
    if not reached_void:
        return pos
    walked = abs(cur - pos)
    while walked < max_walk:
        nxt = cur + step
        if nxt < 0 or nxt >= limit:
            break
        r, c = (nxt, fixed) if vertical else (fixed, nxt)
        if fine_floor[r, c] != 0 or ring[r, c] == 0:
            break
        cur = nxt
        walked += 1
    return cur


def _extract_supported_runs(
    void_mask: np.ndarray, floor: np.ndarray, work_ppg: int, min_span: int, max_thick: int
) -> tuple[list[_PartitionRun], list[_PartitionRun]]:
    if not void_mask.any():
        return [], []
    h_mask = cv2.morphologyEx(void_mask, cv2.MORPH_OPEN, np.ones((1, min_span), np.uint8))
    v_mask = cv2.morphologyEx(void_mask, cv2.MORPH_OPEN, np.ones((min_span, 1), np.uint8))

    def collect(mask: np.ndarray, vertical: bool) -> tuple[list[_PartitionRun], np.ndarray]:
        kept = np.zeros_like(mask)
        out: list[_PartitionRun] = []
        n, component_ids_raw, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        component_ids = np.asarray(component_ids_raw, dtype=np.int32)
        for i in range(1, n):
            x, y, w, h, _ = stats[i]
            span, thick = (h, w) if vertical else (w, h)
            if span < min_span or thick > max_thick:
                continue
            sub = component_ids[y : y + h, x : x + w] == i
            kept[y : y + h, x : x + w][sub] = 1
            ys, xs = np.nonzero(sub)
            centre = (float(xs.mean() + x) if vertical else float(ys.mean() + y)) + 0.5
            lo = int(y if vertical else x)
            hi = int((y + h) if vertical else (x + w))
            out.append(
                _PartitionRun(
                    centre / work_ppg,
                    lo / work_ppg,
                    hi / work_ppg,
                    int(ys[0] + y),
                    int(xs[0] + x),
                )
            )
        return out, kept

    h_raw, h_kept = collect(h_mask, vertical=False)
    v_raw, v_kept = collect(v_mask, vertical=True)
    if not h_raw and not v_raw:
        return [], []
    union = (h_kept | v_kept).astype(np.uint8)
    near_void = cv2.dilate((floor == 0).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    n_u, u_raw = cv2.connectedComponents(union, connectivity=8)
    u_ids = np.asarray(u_raw, dtype=np.int32)
    supported = np.zeros(n_u, dtype=bool)
    supported[u_ids[near_void]] = True
    supported[0] = False
    return _keep_supported_runs(h_raw, u_ids, supported), _keep_supported_runs(
        v_raw, u_ids, supported
    )


def _thin_void_partitions(
    floor: np.ndarray, dist_sharp: np.ndarray, dist_raw: np.ndarray, med: float, work_ppg: int
) -> tuple[np.ndarray, list[Segment]]:
    """Extract supported straight void-coloured partitions bridged by morphological closing."""
    void_core = ((floor > 0) & (dist_sharp <= 0.25 * med)).astype(np.uint8)
    if not void_core.any():
        return floor, []
    min_span = round(0.5 * work_ppg)
    max_thick = max(3, int(0.3 * work_ppg)) | 1
    h_runs, v_runs = _extract_supported_runs(void_core, floor, work_ppg, min_span, max_thick)
    if not h_runs and not v_runs:
        return floor, []
    # Use preblur perpendicular evidence only for 2D grid rejection, never to recover walls.
    void_aux = ((floor > 0) & ((dist_sharp <= 0.25 * med) | (dist_raw <= 0.35 * med))).astype(
        np.uint8
    )
    h_evidence, v_evidence = _extract_supported_runs(void_aux, floor, work_ppg, min_span, max_thick)
    h_runs, v_runs = _filter_repeating_grid(h_runs, v_runs, h_evidence, v_evidence)
    if not h_runs and not v_runs:
        return floor, []

    # Restore sharp floor corners at T-junctions where MORPH_OPEN indented the outer wall.
    part_mask = np.zeros_like(floor)
    for r in h_runs:
        cv2.line(
            part_mask,
            (round(r.lo * work_ppg), round(r.centre * work_ppg)),
            (round(r.hi * work_ppg), round(r.centre * work_ppg)),
            1,
            thickness=3,
        )
    for r in v_runs:
        cv2.line(
            part_mask,
            (round(r.centre * work_ppg), round(r.lo * work_ppg)),
            (round(r.centre * work_ppg), round(r.hi * work_ppg)),
            1,
            thickness=3,
        )
    k_corner = np.ones((2 * max_thick + 1, 2 * max_thick + 1), np.uint8)
    near_part = cv2.dilate(part_mask, k_corner) > 0
    near_floor = cv2.dilate(floor, k_corner) > 0
    floor = floor.copy()
    floor[(floor == 0) & near_part & near_floor & (dist_sharp > 0.55 * med)] = 1

    fine_ppg = _SUBPIXEL * work_ppg
    inset_px = max(1, round(INSET * fine_ppg))
    fine_floor = np.pad(_upsampled(floor), inset_px)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2 * inset_px + 1, 2 * inset_px + 1))
    ring = np.asarray(cv2.dilate(fine_floor, kernel))
    max_walk = round(0.4 * fine_ppg)

    segs: list[Segment] = []
    for vertical, runs in ((False, h_runs), (True, v_runs)):
        for r in runs:
            fixed = round(r.centre * fine_ppg) + inset_px
            p0 = round(r.lo * fine_ppg) + inset_px
            p1 = round(r.hi * fine_ppg) + inset_px - 1
            p0 = _walk_to_ring(fine_floor, ring, fixed, p0, -1, vertical, max_walk)
            p1 = _walk_to_ring(fine_floor, ring, fixed, p1, 1, vertical, max_walk)
            a_coord = round((p0 - inset_px + 0.5) / fine_ppg, 6)
            b_coord = round((p1 - inset_px + 0.5) / fine_ppg, 6)
            c_coord = round(r.centre, 6)
            if vertical:
                segs.append(((c_coord, a_coord), (c_coord, b_coord)))
            else:
                segs.append(((a_coord, c_coord), (b_coord, c_coord)))
    return floor, segs


def floor_crossing(
    floor: np.ndarray, work_ppg: int, partition_segs: Sequence[Segment] = ()
) -> Crossing:
    """Tells whether a segment (grid units) touches the floor, for keeping merged walls off it."""
    fine_ppg = _SUBPIXEL * work_ppg
    # the mask is a few pixels coarser than the drawn floor, so keep a small margin outside it
    margin = max(1, round(min(INSET / 2, 0.025) * fine_ppg))
    fine_floor = _upsampled(floor)
    kernel = np.ones((2 * margin + 1, 2 * margin + 1), np.uint8)
    guard_raw = np.asarray(cv2.dilate(fine_floor, kernel))
    ridge = _thin_partition_ridge(fine_floor, guard_raw, kernel, round(0.5 * fine_ppg))
    guard_raw[ridge] = 0
    thickness = max(5, 2 * margin + 1)
    for a, b in partition_segs:
        p0 = (round(a[0] * fine_ppg), round(a[1] * fine_ppg))
        p1 = (round(b[0] * fine_ppg), round(b[1] * fine_ppg))
        cv2.line(guard_raw, p0, p1, 0, thickness=thickness)
    guard = guard_raw.astype(bool)

    def crosses(seg: Segment) -> bool:
        return _touches_mask(guard, np.array(seg[0]) * fine_ppg, np.array(seg[1]) * fine_ppg)

    return crosses


def _contradicts_band(
    lab: np.ndarray, ppg: int, centre: Segment, normal: Point, width: float, same_direction: bool
) -> bool:
    middle = np.linspace(*centre, round(math.dist(*centre) * ppg) + 1)[1:-1]
    outside = width / 2 + 0.1
    offsets = np.array([-outside, -width / 4, 0, width / 4, outside])
    tracks = middle + offsets[:, None, None] * normal
    samples = np.rint(tracks * ppg).astype(int)
    x, y = samples[..., 0], samples[..., 1]
    if x.min() < 0 or y.min() < 0 or x.max() >= lab.shape[1] or y.max() >= lab.shape[0]:
        return False
    colours = lab[y, x].astype(float)
    first, second = colours[1:-1] - colours[0], colours[-1] - colours[1:-1]
    # A thin plank seam can occupy one track. The other two must match both sides in 8-bit Lab.
    flat = (np.linalg.norm(first, axis=-1) < 6) & (np.linalg.norm(second, axis=-1) < 6)
    if (flat.sum(axis=0) >= 2).mean() >= 0.8:
        return True
    # A highlight or rim can reverse one edge. Require two clear steps on all three tracks.
    rising = (first[..., 0] > 15) & (second[..., 0] > 15)
    return same_direction and bool(rising.all(axis=0).mean() >= 0.8)


def paired_edges(rgb: np.ndarray, ppg: float) -> list[WallBand]:
    """Centrelines and thicknesses of bands between parallel edges 0.1-0.5 grid apart."""
    img, work_ppg = resize_to_ppg(rgb, ppg)
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB)
    gray = cv2.cvtColor(cv2.GaussianBlur(img, (0, 0), 1.0), cv2.COLOR_RGB2GRAY)
    detected = cv2.createLineSegmentDetector().detect(gray)[0]
    if detected is None:
        return []
    arr = (detected.reshape(-1, 4) / work_ppg).astype(np.float64)
    dx = arr[:, 2] - arr[:, 0]
    dy = arr[:, 3] - arr[:, 1]
    lengths = np.hypot(dx, dy)
    keep = lengths >= 0.3
    arr, dx, dy, lengths = arr[keep], dx[keep], dy[keep], lengths[keep]
    if len(arr) < 2:
        return []
    ux = dx / lengths
    uy = dy / lengths
    x1, y1, x2, y2 = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
    mx = (x1 + x2) * 0.5
    my = (y1 + y2) * 0.5
    out: list[WallBand] = []
    for i in range(len(arr) - 1):
        ux_i, uy_i = float(ux[i]), float(uy[i])
        x1_i, y1_i, len1 = float(x1[i]), float(y1[i]), float(lengths[i])
        sl = slice(i + 1, None)
        idx = np.flatnonzero(np.abs(ux_i * uy[sl] - uy_i * ux[sl]) <= 0.05)
        if not idx.size:
            continue
        j = idx + (i + 1)
        signed = (mx[j] - x1_i) * uy_i - (my[j] - y1_i) * ux_i
        d = np.abs(signed)
        dist_ok = (d >= 0.1) & (d <= 0.5)
        if not dist_ok.any():
            continue
        j, signed, d = j[dist_ok], signed[dist_ok], d[dist_ok]
        u1 = (x1[j] - x1_i) * ux_i + (y1[j] - y1_i) * uy_i
        u2 = (x2[j] - x1_i) * ux_i + (y2[j] - y1_i) * uy_i
        lo = np.maximum(0.0, np.minimum(u1, u2))
        hi = np.minimum(len1, np.maximum(u1, u2))
        ov = hi - lo >= 0.4
        if not ov.any():
            continue
        for k, sg, dk, lok, hik in zip(
            j[ov].tolist(),
            signed[ov].tolist(),
            d[ov].tolist(),
            lo[ov].tolist(),
            hi[ov].tolist(),
            strict=False,
        ):
            sgn = 1.0 if sg > 0 else -1.0
            ox, oy = uy_i * dk * 0.5 * sgn, -ux_i * dk * 0.5 * sgn
            centre = (
                (x1_i + ux_i * lok + ox, y1_i + uy_i * lok + oy),
                (x1_i + ux_i * hik + ox, y1_i + uy_i * hik + oy),
            )
            # LSD polarity: (uy, -ux) points to the lighter side of the first edge.
            same_direction = bool(ux_i * dx[k] + uy_i * dy[k] > 0)
            if _contradicts_band(lab, work_ppg, centre, (uy_i, -ux_i), dk, same_direction):
                continue
            out.append(WallBand(centre, dk))
    return _dedupe(out, tol=0.15)


def _dedupe(segs: list[WallBand], tol: float) -> list[WallBand]:
    """Drop segments mostly lying on an already-kept longer one (the line detector emits copies)."""
    if not segs:
        return []
    tol2 = tol * tol
    kept: list[WallBand] = []
    # (ax, ay, dx, dy, inv_len2, minx, maxx, miny, maxy) expanded by tol for fast AABB pruning.
    kept_meta: list[tuple[float, float, float, float, float, float, float, float, float]] = []
    for band in sorted(segs, key=lambda s: -math.dist(*s.centreline)):
        (ax, ay), (bx, by) = band.centreline
        dx_b, dy_b = bx - ax, by - ay
        length = math.hypot(dx_b, dy_b)
        b_minx, b_maxx = (ax, bx) if ax <= bx else (bx, ax)
        b_miny, b_maxy = (ay, by) if ay <= by else (by, ay)
        near = [
            m
            for m in kept_meta
            if b_minx <= m[6] and b_maxx >= m[5] and b_miny <= m[8] and b_maxy >= m[7]
        ]
        if near:
            n = max(2, int(length / 0.1))
            total = n + 1
            hits = 0
            for idx in range(total):
                px = ax + dx_b * idx / n
                py = ay + dy_b * idx / n
                for kx, ky, kdx, kdy, inv_l2, minx, maxx, miny, maxy in near:
                    if not (minx <= px <= maxx and miny <= py <= maxy):
                        continue
                    if inv_l2 == 0.0:
                        ex, ey = px - kx, py - ky
                    else:
                        t = ((px - kx) * kdx + (py - ky) * kdy) * inv_l2
                        if t < 0.0:
                            t = 0.0
                        elif t > 1.0:
                            t = 1.0
                        ex = px - (kx + t * kdx)
                        ey = py - (ky + t * kdy)
                    if ex * ex + ey * ey <= tol2:
                        hits += 1
                        break
                if hits / total >= 0.6 or (hits + total - 1 - idx) / total < 0.6:
                    break
            if hits / total >= 0.6:
                continue
        kept.append(band)
        len2 = dx_b * dx_b + dy_b * dy_b
        kept_meta.append(
            (
                ax,
                ay,
                dx_b,
                dy_b,
                0.0 if len2 == 0.0 else 1.0 / len2,
                b_minx - tol,
                b_maxx + tol,
                b_miny - tol,
                b_maxy + tol,
            )
        )
    return kept


_PIXEL_MAX_COLOURS = 256
_PIXEL_BORDER_SHARE = 0.05
_PIXEL_BORDER_COVER = 0.80
_PIXEL_FLOOR_FRAC = 0.05
_PIXEL_COOCCUR_MIN = 0.02
_PIXEL_COOCCUR_SHARE = 0.50
_PIXEL_MEDIAN_FLOOR = 0.40
_PIXEL_AMBIGUOUS_MAX = 0.05
_PIXEL_UPRIGHT_CORE = 0.20
_PIXEL_UPRIGHT_FILL = 0.50
_PIXEL_UPRIGHT_NORTH_MIN = 0.50
_PIXEL_UPRIGHT_OTHER_MAX = 0.25
_PIXEL_SCALE = 10


def _cell_fractions(mask: np.ndarray, ys: np.ndarray, xs: np.ndarray) -> np.ndarray:
    col_sums = np.add.reduceat(mask.astype(np.int32), xs[:-1], axis=1)
    cell_sums = np.add.reduceat(col_sums, ys[:-1], axis=0)
    return cell_sums / np.outer(np.diff(ys), np.diff(xs))


def _merge_runs(
    flags: np.ndarray, coord: float, *, vertical: bool, scale: int = 1
) -> list[Segment]:
    """Merge contiguous exposed grid edges with the same orientation into collinear segments."""
    segs: list[Segment] = []
    start: int | None = None
    kind = 0
    for i, val in enumerate(flags.tolist()):
        if val != kind:
            if start is not None:
                a, b = round(start / scale, 6), round(i / scale, 6)
                segs.append(((coord, a), (coord, b)) if vertical else ((a, coord), (b, coord)))
            start = i if val else None
            kind = val
    if start is not None:
        a, b = round(start / scale, 6), round(len(flags) / scale, 6)
        segs.append(((coord, a), (coord, b)) if vertical else ((a, coord), (b, coord)))
    return segs


def _dark_runs(gray: np.ndarray, scale: int) -> list[_PartitionRun]:
    kernel = np.ones((1, round(0.6 * scale) | 1), np.uint8)
    bands = cv2.morphologyEx((gray < 40).astype(np.uint8), cv2.MORPH_OPEN, kernel)
    stats = cv2.connectedComponentsWithStats(bands)[2]
    return [
        _PartitionRun(float(y + h / 2) / scale, int(x) / scale, int(x + w) / scale)
        for x, y, w, h, area in stats[1:]
        if 0.15 * scale <= h <= 0.4 * scale and area >= 0.7 * w * h
    ]


def framed_walls(
    rgb: np.ndarray, ppg: float, bands: list[WallBand]
) -> tuple[list[Polyline], list[Segment]] | None:
    """Recover a closed network of ink bands with repeated light insets off the grid."""
    img, scale = resize_to_ppg(rgb, ppg)
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    horizontal, vertical = _dark_runs(gray, scale), _dark_runs(gray.T, scale)
    walls: list[Polyline] = []
    portals: list[Segment] = []
    for upright, runs, cross, image in (
        (False, horizontal, vertical, gray),
        (True, vertical, horizontal, gray.T),
    ):
        for run in runs:
            joints = sorted(other.centre for other in cross if _runs_cross(run, other))
            # Do not replace the general detector with a partial floor plan.
            if len(joints) < 2 or joints[0] - run.lo > 0.25 or run.hi - joints[-1] > 0.25:
                return None
            y = round(run.centre * scale)
            # An insert retains dark rails on both sides, unlike a break in the wall.
            rail = round(0.075 * scale)
            bright = (image[y] >= 55) & (image[y - rail] < 40) & (image[y + rail - 1] < 40)
            inserts = _merge_runs(bright, run.centre, vertical=upright, scale=scale)
            for lo, hi in zip(joints, joints[1:], strict=False):
                walls.append(
                    [(run.centre, lo), (run.centre, hi)]
                    if upright
                    else [(lo, run.centre), (hi, run.centre)]
                )
                for a, b in inserts:
                    start, end = a[int(upright)], b[int(upright)]
                    if lo < start < end < hi and 0.5 <= end - start <= 2:
                        portals.append((a, b))
    if len(portals) < 2:
        return None
    # Long paired edges away from the frame can be lighter interior partitions.
    for band in bands:
        a, b = band.centreline
        if math.dist(a, b) >= 2:
            middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if all(dist_to_segment(middle, (p, q)) > 0.25 for p, q in walls):
                return None
    return walls, portals


def _upright_wall_faces(
    packed: np.ndarray,
    border_colours: set[int],
    floor: np.ndarray,
    ys: np.ndarray,
    xs: np.ndarray,
) -> np.ndarray:
    """Detect painted upright north wall faces above walkable floor cells from image evidence."""
    north_adj = np.zeros_like(floor)
    north_adj[:-1, :] = floor[1:, :] & ~floor[:-1, :]
    if not north_adj.any():
        return np.zeros_like(floor)
    other_adj = np.zeros_like(floor)
    other_adj[1:, :] |= floor[:-1, :]
    other_adj[:, :-1] |= floor[:, 1:]
    other_adj[:, 1:] |= floor[:, :-1]
    other_adj &= ~floor & ~north_adj
    non_bg = ~np.isin(packed, list(border_colours))
    painted = np.zeros_like(floor)
    for r, c in np.argwhere(north_adj | other_adj):
        y0, y1 = int(ys[r]), int(ys[r + 1])
        x0, x1 = int(xs[c]), int(xs[c + 1])
        my = max(1, int((y1 - y0) * _PIXEL_UPRIGHT_CORE))
        mx = max(1, int((x1 - x0) * _PIXEL_UPRIGHT_CORE))
        core = non_bg[y0 + my : y1 - my, x0 + mx : x1 - mx]
        if core.size and float(core.mean()) >= _PIXEL_UPRIGHT_FILL:
            painted[r, c] = True
    north_rate = float(painted[north_adj].mean())
    other_rate = float(painted[other_adj].mean()) if other_adj.any() else 0.0
    if north_rate < _PIXEL_UPRIGHT_NORTH_MIN or other_rate > _PIXEL_UPRIGHT_OTHER_MAX:
        return np.zeros_like(floor)
    return north_adj & painted


def _pixel_crossing(floor: np.ndarray, upright: np.ndarray) -> Crossing:
    """Keep cleanup snapping from pulling pixel walls onto walkable floor or upright wall faces."""
    scale = 2 * _PIXEL_SCALE
    margin = max(1, round(INSET / 2 * scale))
    fine_floor = np.repeat(np.repeat(floor.astype(np.uint8), scale, axis=0), scale, axis=1)
    guard = cv2.dilate(fine_floor, np.ones((2 * margin + 1, 2 * margin + 1), np.uint8)).astype(bool)
    if upright.any():
        # Leave each upright face's far (north) edge y=r unblocked while guarding its painted body.
        fine_up = np.repeat(np.repeat(upright.astype(np.uint8), scale, axis=0), scale, axis=1)
        up_guard = cv2.dilate(fine_up, np.ones((1, 2 * margin + 1), np.uint8)).astype(bool)
        for r, c in np.argwhere(upright):
            y0 = int(r) * scale
            x0, x1 = (
                max(0, int(c) * scale - margin),
                min(guard.shape[1], (int(c) + 1) * scale + margin),
            )
            up_guard[y0, x0:x1] = False
            guard[y0, x0:x1] = False
        guard |= up_guard

    def crosses(seg: Segment) -> bool:
        return _touches_mask(guard, np.array(seg[0]) * scale, np.array(seg[1]) * scale)

    return crosses


@dataclass
class PixelFloor:
    segments: list[Segment]
    blocked: Crossing
    floor: np.ndarray
    upright: np.ndarray


def pixel_floor_walls(rgb: np.ndarray, ppg: float) -> PixelFloor | None:
    """Exposed grid-aligned floor edges for discrete-palette pixel-art maps, or None to fall back.

    Excludes border/background colours before picking the two dominant repeated floor colours so
    background-heavy layouts cannot hijack the floor palette. Reveals INSET past floor edges and
    full painted upright north wall faces where present.
    """
    height, width = rgb.shape[:2]
    if ppg < 8:
        return None
    cols, rows = round(width / ppg), round(height / ppg)
    if cols < 4 or rows < 4:
        return None
    if abs(width / ppg - cols) > 0.05 or abs(height / ppg - rows) > 0.05:
        return None
    # Reject high-colour images before packing and sorting every pixel.
    sample = rgb[::8, ::8]
    sample_packed = (
        (sample[..., 0].astype(np.uint32) << 16)
        | (sample[..., 1].astype(np.uint32) << 8)
        | sample[..., 2].astype(np.uint32)
    )
    if len(np.unique(sample_packed)) > _PIXEL_MAX_COLOURS:
        return None
    packed = (
        (rgb[..., 0].astype(np.uint32) << 16)
        | (rgb[..., 1].astype(np.uint32) << 8)
        | rgb[..., 2].astype(np.uint32)
    )
    vals, counts = np.unique(packed, return_counts=True)
    if not (3 <= len(vals) <= _PIXEL_MAX_COLOURS):
        return None
    bw = max(2, int(0.02 * min(height, width)))
    border = np.concatenate(
        [
            packed[:bw].ravel(),
            packed[-bw:].ravel(),
            packed[:, :bw].ravel(),
            packed[:, -bw:].ravel(),
        ]
    )
    bvals, bcounts = np.unique(border, return_counts=True)
    dominant_border = bcounts / border.size >= _PIXEL_BORDER_SHARE
    if float(bcounts[dominant_border].sum() / border.size) < _PIXEL_BORDER_COVER:
        return None
    border_colours = set(bvals[dominant_border].tolist())
    non_border = [int(vals[i]) for i in np.argsort(-counts) if int(vals[i]) not in border_colours]
    if len(non_border) < 2:
        return None
    ys = np.rint(np.linspace(0, height, rows + 1)).astype(int)
    xs = np.rint(np.linspace(0, width, cols + 1)).astype(int)
    f0 = _cell_fractions(packed == non_border[0], ys, xs)
    f1 = _cell_fractions(packed == non_border[1], ys, xs)
    combined = f0 + f1
    floor = combined > _PIXEL_FLOOR_FRAC
    floor_count = int(floor.sum())
    if floor_count < 4 or not (0.05 <= floor_count / (rows * cols) <= 0.95):
        return None
    cooccur = float(
        ((f0 > _PIXEL_COOCCUR_MIN) & (f1 > _PIXEL_COOCCUR_MIN) & floor).sum() / floor_count
    )
    if cooccur < _PIXEL_COOCCUR_SHARE or float(np.median(combined[floor])) < _PIXEL_MEDIAN_FLOOR:
        return None
    if float(((combined > 0) & ~floor).mean()) > _PIXEL_AMBIGUOUS_MAX:
        return None
    upright = _upright_wall_faces(packed, border_colours, floor, ys, xs)
    step = max(1, round(INSET * _PIXEL_SCALE))
    fine_floor = np.repeat(
        np.repeat(floor.astype(np.uint8), _PIXEL_SCALE, axis=0), _PIXEL_SCALE, axis=1
    )
    revealed = cv2.dilate(fine_floor, np.ones((2 * step + 1, 2 * step + 1), np.uint8)).astype(bool)
    if upright.any():
        fine_up = np.repeat(
            np.repeat(upright.astype(np.uint8), _PIXEL_SCALE, axis=0), _PIXEL_SCALE, axis=1
        )
        revealed |= cv2.dilate(fine_up, np.ones((1, 2 * step + 1), np.uint8)).astype(bool)
    segs: list[Segment] = []
    h_diff = revealed[1:, :].astype(np.int8) - revealed[:-1, :].astype(np.int8)
    for y in range(1, revealed.shape[0]):
        segs.extend(
            _merge_runs(
                h_diff[y - 1], round(y / _PIXEL_SCALE, 6), vertical=False, scale=_PIXEL_SCALE
            )
        )
    v_diff = revealed[:, 1:].astype(np.int8) - revealed[:, :-1].astype(np.int8)
    for x in range(1, revealed.shape[1]):
        segs.extend(
            _merge_runs(
                v_diff[:, x - 1], round(x / _PIXEL_SCALE, 6), vertical=True, scale=_PIXEL_SCALE
            )
        )
    if upright.any():
        # Preserve a structural divider along y=r when floor sits directly above an upright face.
        seam = upright[1:, :] & floor[:-1, :]
        for r in range(1, rows):
            for (a, _), (b, _) in _merge_runs(
                seam[r - 1].astype(np.int8), float(r), vertical=False
            ):
                c0, c1 = int(a), int(b)
                x0 = round(c0 - INSET, 6) if (c0 == 0 or not floor[r - 1, c0 - 1]) else float(c0)
                x1 = round(c1 + INSET, 6) if (c1 == cols or not floor[r - 1, c1]) else float(c1)
                segs.append(((x0, float(r)), (x1, float(r))))
    if not segs:
        return None
    return PixelFloor(segs, _pixel_crossing(floor, upright), floor, upright)


def _crosswall_span(
    distance: np.ndarray, ppg: int, contrast: float, lo: float, hi: float, middle: float
) -> tuple[float, float, float] | None:
    """Two continuous trim lines must enclose a void-coloured strip across the passage."""
    start, stop = round((lo + 2 * INSET) * ppg), round((hi - 2 * INSET) * ppg)
    radius = round(0.25 * ppg)
    row = round(middle * ppg)
    if row < radius or row + radius > len(distance) or stop - start < 0.5 * ppg:
        return None
    strip = distance[row - radius : row + radius, start:stop]
    # A few bright pixels from floor texture are not a continuous edge.
    profile = np.percentile(strip, 20, axis=1)
    top = int(np.argmax(profile[:radius]))
    bottom = radius + int(np.argmax(profile[radius:]))
    if not 0.15 * ppg <= bottom - top <= 0.4 * ppg:
        return None
    if min(profile[top], profile[bottom]) < 0.65 * contrast:
        return None
    if np.percentile(strip[top + 2 : bottom - 1], 90) > 0.35 * contrast:
        return None
    # Find the side faces on the same strip. Averaging the contour shoulders
    # instead would pull the side wall towards a bevel at the room entrance.
    band = distance[row - radius + top + 1 : row - radius + bottom]
    edges = []
    for offset, sign in ((lo, -1), (hi, 1)):
        x = round(offset * ppg)
        first = max(0, x - radius)
        support = np.median(band[:, first : x + radius + 1], axis=0)
        strong = np.flatnonzero(support >= 0.65 * contrast)
        if not len(strong):
            return None
        edge = strong[-1] if sign < 0 else strong[0]
        edges.append((first + edge + 0.5) / ppg + sign * INSET)
    return edges[0], edges[1], (row - radius + (top + bottom + 1) / 2) / ppg


def _square_crosswalls(
    segments: list[Segment], distance: np.ndarray, ppg: int, contrast: float, blocked: Crossing
) -> list[Segment]:
    """Replace opposing V-shaped shadows with two side walls and a solid crosswall."""
    moved: dict[Point, Point] = {}
    dividers: list[Segment] = []
    previous = {b: a for a, b in segments}
    following = dict(segments)
    for axis in (0, 1):
        along = 1 - axis
        tips = []
        for a, p in segments:
            b = following[p]
            if abs(a[axis] - b[axis]) > 0.3:
                continue
            if not min(a[along], b[along]) < p[along] < max(a[along], b[along]):
                continue
            if not 0.3 <= abs(a[along] - b[along]) <= 1:
                continue
            offset = (a[axis] + b[axis]) / 2
            if 0.3 <= abs(p[axis] - offset) <= 0.8:
                tips.append((offset, a, p, b))

        for lo, a, left, b in tips:
            if left[axis] <= lo or any(p in moved for p in (a, left, b)):
                continue
            for hi, c, right, d in tips:
                if (
                    right[axis] >= hi
                    or any(p in moved for p in (c, right, d))
                    or not 0.9 <= hi - lo <= 1.8
                ):
                    continue
                if math.dist(left, right) > 0.6 or abs(left[along] - right[along]) > 0.15:
                    continue
                span = _crosswall_span(
                    distance if axis == 0 else distance.T,
                    ppg,
                    contrast,
                    lo,
                    hi,
                    (left[along] + right[along]) / 2,
                )
                if span is None:
                    continue
                west, east, centre = span
                change: dict[Point, Point] = {}
                for start, tip, end, offset in ((a, left, b, west), (c, right, d, east)):
                    for p in (start, tip, end):
                        y = centre if p == tip else p[along]
                        change[p] = (offset, y) if axis == 0 else (y, offset)
                    for p, links in ((start, previous), (end, following)):
                        q = links[p]
                        while (
                            q not in change
                            and abs(q[axis] - offset) <= 0.2
                            and abs(q[along] - centre) <= 1.5
                        ):
                            y = q[along]
                            change[q] = (offset, y) if axis == 0 else (y, offset)
                            q = links[q]
                divider = (change[left], change[right])
                # Closing the floor mask can paint over the divider. Its raw
                # strip is the evidence for the wall; still guard both rails.
                if any(
                    blocked((change.get(u, u), change.get(v, v))) and not blocked((u, v))
                    for u, v in segments
                    if u in change or v in change
                ):
                    continue
                moved.update(change)
                dividers.append(divider)
                break
    return [(moved.get(a, a), moved.get(b, b)) for a, b in segments] + dividers


def detect_walls(
    rgb: np.ndarray,
    ppg: float,
    strategy: WallStrategy,
    *,
    auto: WallStrategy,
) -> tuple[list[Segment] | list[WallBand], Crossing | None]:
    """Return raw segments and, for floor-boundary, a floor-crossing check."""
    if strategy == "paired-edges":
        return paired_edges(rgb, ppg), None
    floor, work_ppg, dist_sharp, dist_raw, med = _floor_features(rgb, ppg)
    if auto == "floor-boundary":
        floor, partitions = _thin_void_partitions(floor, dist_sharp, dist_raw, med, work_ppg)
    else:
        partitions = []
    # Partition ends were fitted to the original ring by _thin_void_partitions.
    fit_faces = auto == "floor-boundary" and not partitions
    walls = floor_mask_walls(floor, work_ppg, fit_faces=fit_faces)
    blocked = floor_crossing(floor, work_ppg, partitions)
    if fit_faces:
        walls = _square_crosswalls(walls, dist_raw, work_ppg, med, blocked)
    return walls + partitions, blocked
