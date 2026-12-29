"""Concentric curved wall band detection, straight wall band tracing, and gap portals.

All output coordinates are in grid units. Only fires when well-supported concentric curved
wall bands are present; otherwise returns None so the caller keeps existing detection.
"""

import math
from dataclasses import dataclass

import cv2
import numpy as np

from map_to_uvtt.detection.common import (
    Point,
    Polyline,
    Segment,
    WallBand,
    connected_components,
    resize_to_ppg,
)
from map_to_uvtt.detection.common import (
    rounded_point as _pt,
)
from map_to_uvtt.detection.wall_cleanup import clean_walls, merge_collinear

COARSE_PPG = 12
MIN_RADIUS = 1.8
MAX_RADIUS = 12.0
MIN_BAND_WIDTH = 0.25
MAX_BAND_WIDTH = 1.15
MIN_EDGE_COV = 0.50
MAX_SPOKE_RATIO = 1.20
MIN_GAP_PORTAL = 0.55
MAX_GAP_PORTAL = 2.30
BRIDGE_GAP = 0.45
MIN_BUILDING_LENGTH = 6.0


@dataclass(frozen=True)
class CurvedBand:
    cx: float
    cy: float
    r_in: float
    r_out: float

    @property
    def r_mid(self) -> float:
        return (self.r_in + self.r_out) / 2

    @property
    def thickness(self) -> float:
        return self.r_out - self.r_in

    def pt_at(self, deg: float) -> Point:
        rad = math.radians(deg % 360.0)
        return _pt(self.cx + self.r_mid * math.cos(rad), self.cy + self.r_mid * math.sin(rad))


@dataclass
class CurvedWallResult:
    structural_walls: list[Polyline]
    object_outlines: list[Polyline]
    gap_portals: list[tuple[Point, Point]]


def _coarse_centers(rgb: np.ndarray, ppg: float) -> list[Point]:
    """Find candidate circle centres via gradient-ray voting at coarse resolution."""
    coarse, cg = resize_to_ppg(rgb, ppg, COARSE_PPG)
    gray = cv2.cvtColor(cv2.GaussianBlur(coarse, (0, 0), 1.0), cv2.COLOR_RGB2GRAY)
    ch, cw = gray.shape
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    thresh = max(30.0, float(np.percentile(mag, 90)))
    ys, xs = np.nonzero(mag >= thresh)
    if len(xs) == 0:
        return []
    ux = gx[ys, xs] / mag[ys, xs]
    uy = gy[ys, xs] / mag[ys, xs]

    r_min = int(2.0 * cg)
    r_max = int(min(MAX_RADIUS * cg, min(ch, cw) * 0.48))
    if r_min >= r_max:
        return []
    acc_flat = np.zeros(ch * cw, dtype=np.float32)
    for sign in (-1.0, 1.0):
        for r in range(r_min, r_max + 1, 2):
            cx = np.rint(xs + sign * r * ux).astype(np.int32)
            cy = np.rint(ys + sign * r * uy).astype(np.int32)
            ok = (cx >= 0) & (cx < cw) & (cy >= 0) & (cy < ch)
            counts = np.bincount(cy[ok] * cw + cx[ok], minlength=ch * cw)
            acc_flat += counts.astype(np.float32) * (1.0 / math.sqrt(r))
    acc = acc_flat.reshape(ch, cw)
    acc_blur = cv2.GaussianBlur(acc, (0, 0), 1.5)
    k = max(3, int(2 * cg) | 1)
    dil = cv2.dilate(acc_blur, np.ones((k, k), np.uint8))
    peaks = np.argwhere((acc_blur == dil) & (acc_blur >= 3.0))
    peaks_sorted = sorted(peaks.tolist(), key=lambda p: -float(acc_blur[p[0], p[1]]))[:8]
    return [(px / cg, py / cg) for py, px in peaks_sorted]


def _band_has_wall_contrast(
    lab: np.ndarray,
    gx: np.ndarray,
    gy: np.ndarray,
    g: int,
    band: CurvedBand,
) -> bool:
    """Reject flat concentric outlines and monotone lightness ramps."""
    h, w = lab.shape[:2]
    thetas = np.linspace(0, 2 * math.pi, 180, endpoint=False)
    cos_t = np.cos(thetas)
    sin_t = np.sin(thetas)

    def edge_at(r0: float) -> np.ndarray:
        rs = np.linspace(r0 - 0.12, r0 + 0.12, 5)
        xe = np.clip(np.rint(band.cx * g + rs[:, None] * g * cos_t[None, :]).astype(int), 0, w - 1)
        ye = np.clip(np.rint(band.cy * g + rs[:, None] * g * sin_t[None, :]).astype(int), 0, h - 1)
        gr = gx[ye, xe] * cos_t[None, :] + gy[ye, xe] * sin_t[None, :]
        return np.abs(gr).max(axis=0)

    walled = np.minimum(edge_at(band.r_in), edge_at(band.r_out)) >= 20.0
    if float(walled.mean()) < 0.40:
        return False

    wt = band.thickness
    radii = np.array(
        [
            band.r_in - 0.15,
            band.r_in + 0.25 * wt,
            band.r_mid,
            band.r_out - 0.25 * wt,
            band.r_out + 0.15,
        ]
    )
    xs = np.rint(band.cx * g + radii[:, None] * g * cos_t[None, walled]).astype(int)
    ys = np.rint(band.cy * g + radii[:, None] * g * sin_t[None, walled]).astype(int)
    if xs.min() < 0 or ys.min() < 0 or xs.max() >= w or ys.max() >= h:
        xs = np.clip(xs, 0, w - 1)
        ys = np.clip(ys, 0, h - 1)
    cols = lab[ys, xs]  # (5, n_walled, 3)
    d_in = cols[1:-1] - cols[0:1]
    d_out = cols[-1:] - cols[1:-1]
    flat = (np.linalg.norm(d_in, axis=-1) < 8.0) & (np.linalg.norm(d_out, axis=-1) < 8.0)
    if float((flat.sum(axis=0) >= 2).mean()) >= 0.70:
        return False
    rising = (d_in[..., 0] > 15.0) & (d_out[..., 0] > 15.0)
    falling = (d_in[..., 0] < -15.0) & (d_out[..., 0] < -15.0)
    if float(rising.all(axis=0).mean()) >= 0.80 or float(falling.all(axis=0).mean()) >= 0.80:
        return False
    return True


def _has_radial_spokes(
    gx: np.ndarray, gy: np.ndarray, g: int, cx: float, cy: float, r_in: float
) -> bool:
    """Reject spiral staircases whose radial treads create strong tangential gradients."""
    h, w = gx.shape
    thetas = np.linspace(0, 2 * math.pi, 180, endpoint=False)
    cos_t = np.cos(thetas)[None, :]
    sin_t = np.sin(thetas)[None, :]
    rs = np.arange(0.2, max(0.3, r_in - 0.15), 0.1)
    xs = np.clip(np.rint(cx * g + rs[:, None] * g * cos_t).astype(np.int32), 0, w - 1)
    ys = np.clip(np.rint(cy * g + rs[:, None] * g * sin_t).astype(np.int32), 0, h - 1)
    gr = float(np.abs(gx[ys, xs] * cos_t + gy[ys, xs] * sin_t).mean())
    gt = float(np.abs(-gx[ys, xs] * sin_t + gy[ys, xs] * cos_t).mean())
    return gt / max(gr, 1e-6) > MAX_SPOKE_RATIO


@dataclass(frozen=True)
class _WorkImage:
    lab: np.ndarray
    gx: np.ndarray
    gy: np.ndarray
    ppg: int


def _prepare_work_image(rgb: np.ndarray, ppg: float) -> _WorkImage:
    img, g = resize_to_ppg(rgb, ppg)
    blurred = cv2.GaussianBlur(img, (0, 0), 1.0)
    gray = cv2.cvtColor(blurred, cv2.COLOR_RGB2GRAY).astype(np.float32)
    lab = cv2.cvtColor(blurred, cv2.COLOR_RGB2LAB).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    return _WorkImage(lab=lab, gx=gx, gy=gy, ppg=g)


def _find_curved_bands(rgb: np.ndarray, ppg: float) -> tuple[list[CurvedBand], _WorkImage | None]:
    peaks = _coarse_centers(rgb, ppg)
    if not peaks:
        return [], None
    work = _prepare_work_image(rgb, ppg)
    lab, gx, gy, g = work.lab, work.gx, work.gy, work.ppg
    h, w = lab.shape[:2]

    max_r = min(MAX_RADIUS, min(h, w) / g * 0.48)
    if max_r <= MIN_RADIUS + MIN_BAND_WIDTH:
        return [], work
    thetas = np.linspace(0, 2 * math.pi, 180, endpoint=False)
    cos_t = np.cos(thetas).astype(np.float32)[None, :]
    sin_t = np.sin(thetas).astype(np.float32)[None, :]
    rs = np.arange(MIN_RADIUS, max_r, 0.05)
    dr_cos = rs[:, None] * g * np.cos(thetas)[None, :]
    dr_sin = rs[:, None] * g * np.sin(thetas)[None, :]
    # (gr, gt) is a rotation of (gx, gy), so hypot(gr, gt) == hypot(gx, gy) for every angle.
    thresh = np.maximum(np.float32(25.0), np.float32(0.85) * np.hypot(gx, gy))
    gx_f, gy_f, th_f = gx.ravel(), gy.ravel(), thresh.ravel()

    def radial_cov_from_base(
        base_xs: np.ndarray, base_ys: np.ndarray, shift_x: int, shift_y: int
    ) -> np.ndarray:
        xs = np.clip(base_xs + shift_x, 0, w - 1)
        ys = np.clip(base_ys + shift_y, 0, h - 1)
        idx = ys * w + xs
        gr = gx_f[idx] * cos_t + gy_f[idx] * sin_t
        return (np.abs(gr) > th_f[idx]).mean(axis=1)

    def radial_cov(cx: float, cy: float) -> np.ndarray:
        base_xs = np.rint(cx * g + dr_cos).astype(np.int32)
        base_ys = np.rint(cy * g + dr_sin).astype(np.int32)
        return radial_cov_from_base(base_xs, base_ys, 0, 0)

    def best_pair_score(cov: np.ndarray) -> float:
        hi_idx = np.flatnonzero(cov >= MIN_EDGE_COV)
        best = 0.0
        for a in range(len(hi_idx)):
            i = int(hi_idx[a])
            for b in range(a + 1, len(hi_idx)):
                j = int(hi_idx[b])
                dr = float(rs[j] - rs[i])
                if dr < MIN_BAND_WIDTH:
                    continue
                if dr > MAX_BAND_WIDTH:
                    break
                s = float(cov[i] + cov[j])
                if s > best:
                    best = s
        return best

    found: list[CurvedBand] = []
    for cx0, cy0 in peaks:
        best_s = -1.0
        best_c = (cx0, cy0)
        best_cov: np.ndarray | None = None
        for step, span in ((0.15, 0.45), (0.05, 0.15)):
            bx, by = best_c
            # step * g is exact integer pixels at standard work_ppg=40; otherwise fall back.
            step_px = step * g
            exact_int = abs(step_px - round(step_px)) < 1e-6
            base_xs = np.rint(bx * g + dr_cos).astype(np.int32) if exact_int else None
            base_ys = np.rint(by * g + dr_sin).astype(np.int32) if exact_int else None
            for dx in np.arange(-span, span + 1e-6, step):
                for dy in np.arange(-span, span + 1e-6, step):
                    if step == 0.05 and abs(float(dx)) < 1e-6 and abs(float(dy)) < 1e-6:
                        continue
                    if base_xs is not None and base_ys is not None:
                        cov = radial_cov_from_base(
                            base_xs, base_ys, round(float(dx) * g), round(float(dy) * g)
                        )
                    else:
                        cov = radial_cov(bx + float(dx), by + float(dy))
                    s = best_pair_score(cov)
                    if s > best_s:
                        best_s = s
                        best_c = (bx + float(dx), by + float(dy))
                        best_cov = cov
        if best_s < 2 * MIN_EDGE_COV or best_cov is None:
            continue
        cx, cy = best_c
        cov = best_cov
        hi_idx = np.flatnonzero(cov >= MIN_EDGE_COV)
        if len(hi_idx) < 2:
            continue
        clusters: list[list[int]] = [[int(hi_idx[0])]]
        for idx in hi_idx[1:]:
            if float(rs[int(idx)] - rs[clusters[-1][-1]]) <= 0.65:
                clusters[-1].append(int(idx))
            else:
                clusters.append([int(idx)])
        best_cl: tuple[float, float, float] | None = None
        for cl in clusters:
            r_in, r_out = float(rs[cl[0]]), float(rs[cl[-1]])
            if MIN_BAND_WIDTH <= r_out - r_in <= MAX_BAND_WIDTH:
                sc = float(cov[cl[0]] + cov[cl[-1]])
                if best_cl is None or sc > best_cl[0]:
                    best_cl = (sc, r_in, r_out)
        if best_cl is None:
            continue
        _, r_in, r_out = best_cl
        if _has_radial_spokes(gx, gy, g, cx, cy, r_in):
            continue
        candidate = CurvedBand(cx, cy, r_in, r_out)
        if not _band_has_wall_contrast(lab, gx, gy, g, candidate):
            continue
        if any(
            math.hypot(cx - b.cx, cy - b.cy) < 1.0 and abs(candidate.r_mid - b.r_mid) < 0.5
            for b in found
        ):
            continue
        found.append(candidate)
    return found, work


def _circle_runs(mask: np.ndarray) -> list[tuple[bool, int, int]]:
    """Contiguous (value, start_deg, length_deg) runs around a 360-degree boolean ring."""
    n = len(mask)
    if bool(mask.all()):
        return [(True, 0, n)]
    if not bool(mask.any()):
        return [(False, 0, n)]
    start = next(i for i in range(n) if mask[i] != mask[i - 1])
    runs: list[tuple[bool, int, int]] = []
    cur = bool(mask[start])
    run_s = 0
    for k in range(1, n):
        val = bool(mask[(start + k) % n])
        if val != cur:
            runs.append((cur, (start + run_s) % n, k - run_s))
            cur = val
            run_s = k
    runs.append((cur, (start + run_s) % n, n - run_s))
    return runs


def _extract_ring_runs(
    lab: np.ndarray,
    gx: np.ndarray,
    gy: np.ndarray,
    g: int,
    band: CurvedBand,
) -> tuple[list[tuple[int, int]], list[tuple[Point, Point]]]:
    """Return (wall_arc_runs as (start_deg, len_deg), curved gap portals) for one band."""
    h, w = lab.shape[:2]
    n_ang = 360
    thetas = np.linspace(0, 2 * math.pi, n_ang, endpoint=False)
    cos_t = np.cos(thetas)
    sin_t = np.sin(thetas)
    wt = band.thickness
    r_band = np.linspace(band.r_in + 0.15 * wt, band.r_out - 0.15 * wt, 5)
    xs = np.clip(np.rint(band.cx * g + r_band[:, None] * g * cos_t[None, :]).astype(int), 0, w - 1)
    ys = np.clip(np.rint(band.cy * g + r_band[:, None] * g * sin_t[None, :]).astype(int), 0, h - 1)
    band_lab = lab[ys, xs]  # (5, 360, 3)

    def edge_near(r0: float) -> np.ndarray:
        rs = np.linspace(r0 - 0.12, r0 + 0.12, 5)
        xe = np.clip(np.rint(band.cx * g + rs[:, None] * g * cos_t[None, :]).astype(int), 0, w - 1)
        ye = np.clip(np.rint(band.cy * g + rs[:, None] * g * sin_t[None, :]).astype(int), 0, h - 1)
        return np.abs(gx[ye, xe] * cos_t[None, :] + gy[ye, xe] * sin_t[None, :]).max(axis=0)

    e_in = edge_near(band.r_in)
    e_out = edge_near(band.r_out)
    both = np.minimum(e_in, e_out) >= 20.0
    either = np.maximum(e_in, e_out) >= 20.0
    wall_profile = np.median(band_lab[:, both, :], axis=1)  # (5, 3)
    dist_prof = np.linalg.norm(band_lab - wall_profile[:, None, :], axis=-1).mean(axis=0)
    med_d = float(np.median(dist_prof[both]))
    mad_d = float(np.median(np.abs(dist_prof[both] - med_d)))
    lab_tol = max(18.0, 3.0 * mad_d + 6.0)
    is_wall = (dist_prof <= lab_tol) & either

    min_gap_deg = max(1, int(math.degrees(BRIDGE_GAP / band.r_mid)))
    for val, s, length in _circle_runs(is_wall):
        if not val and length <= min_gap_deg:
            for k in range(length):
                is_wall[(s + k) % n_ang] = True

    arcs: list[tuple[int, int]] = []
    portals: list[tuple[Point, Point]] = []
    for val, s, length in _circle_runs(is_wall):
        if val:
            arcs.append((s, length))
        else:
            pa, pb = band.pt_at(s - 1), band.pt_at(s + length)
            chord = math.dist(pa, pb)
            if MIN_GAP_PORTAL <= chord <= MAX_GAP_PORTAL:
                portals.append((pa, pb))
    return arcs, portals


def _build_ring_polylines(
    band: CurvedBand,
    arcs: list[tuple[int, int]],
    junctions: list[tuple[float, Point]],
) -> list[Polyline]:
    """Convert angular wall runs into smooth polylines, splitting cleanly at T-junctions."""
    r_mid = band.r_mid
    step_deg = max(5.0, min(15.0, math.degrees(2 * math.acos(max(-1.0, 1.0 - 0.04 / r_mid)))))

    polylines: list[Polyline] = []
    for s, length in arcs:
        if length == 360 and not junctions:
            n_steps = max(12, int(math.ceil(360 / step_deg)))
            pts = [band.pt_at(360.0 * i / n_steps) for i in range(n_steps)]
            pts.append(pts[0])
            polylines.append(pts)
            continue
        if length == 360:
            ordered = sorted(((ang % 360.0, pt) for ang, pt in junctions), key=lambda x: x[0])
            unique: list[tuple[float, Point]] = []
            for ang, pt in ordered:
                if unique and abs(ang - unique[-1][0]) < 1e-4:
                    continue
                unique.append((ang, pt))
            if len(unique) > 1 and (unique[0][0] + 360.0 - unique[-1][0]) < 1e-4:
                unique.pop()
            stops = [*unique, (unique[0][0] + 360.0, unique[0][1])]
        else:
            end = s + length - 1
            cuts: list[tuple[float, Point]] = []
            for ang, pt in junctions:
                rel = (ang - s) % 360.0
                if 0.5 < rel < length - 1.5:
                    cuts.append((s + rel, pt))
            cuts.sort(key=lambda x: x[0])
            stops = [(float(s), band.pt_at(s)), *cuts, (float(end), band.pt_at(end))]
        for (a_deg, a_pt), (b_deg, b_pt) in zip(stops, stops[1:], strict=False):
            span = b_deg - a_deg
            if span <= 1e-6:
                continue
            n_steps = max(1, int(math.ceil(span / step_deg)))
            if n_steps == 1 and a_pt == b_pt:
                continue
            degs = np.linspace(a_deg, b_deg, n_steps + 1)
            polylines.append([a_pt, *(band.pt_at(float(d)) for d in degs[1:-1]), b_pt])
    return polylines


def _on_curved_band(seg: Segment, bands: list[CurvedBand]) -> bool:
    (x1, y1), (x2, y2) = seg
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    ux, uy = x2 - x1, y2 - y1
    length = math.hypot(ux, uy)
    if length <= 1e-9:
        return True
    for band in bands:
        d = math.hypot(mx - band.cx, my - band.cy)
        if band.r_in - 0.4 <= d <= band.r_out + 0.4:
            rad_dot = abs((ux * (mx - band.cx) + uy * (my - band.cy)) / (length * max(d, 1e-6)))
            if rad_dot < 0.5:
                return True
    return False


def _has_corner(lines: list[Polyline]) -> bool:
    """Whether a connected straight-wall component has at least one corner or closed loop."""
    if any(line[0] == line[-1] for line in lines):
        return True
    segs = [(a, b) for line in lines for a, b in zip(line, line[1:], strict=False)]
    if len(segs) < 2:
        return False
    angs = [math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi for a, b in segs]
    base = angs[0]
    return any(min(abs(a - base), math.pi - abs(a - base)) >= math.radians(15) for a in angs[1:])


def _trace_straight_walls(
    lab: np.ndarray,
    g: int,
    width_g: float,
    height_g: float,
    bands: list[CurvedBand],
    straight_bands: list[WallBand],
) -> tuple[
    list[Polyline], list[Polyline], list[tuple[Point, Point]], dict[int, list[tuple[float, Point]]]
]:
    """Trace straight wall bands anchored to curved bands and keep connected buildings only."""
    h, w = lab.shape[:2]
    non_ring = [b for b in straight_bands if not _on_curved_band(b.centreline, bands)]
    merged, _ = merge_collinear(non_ring, None)

    # Group collinear segments along the same infinite line
    line_groups: list[list[Segment]] = []
    for seg in merged:
        (x1, y1), (x2, y2) = seg
        ang = math.atan2(y2 - y1, x2 - x1) % math.pi
        placed = False
        for grp in line_groups:
            (ax, ay), (bx, by) = grp[0]
            ang0 = math.atan2(by - ay, bx - ax) % math.pi
            da = abs(ang - ang0)
            if min(da, math.pi - da) <= math.radians(5):
                perp = max(
                    abs((x1 - ax) * math.sin(ang0) - (y1 - ay) * math.cos(ang0)),
                    abs((x2 - ax) * math.sin(ang0) - (y2 - ay) * math.cos(ang0)),
                )
                if perp <= 0.25:
                    grp.append(seg)
                    placed = True
                    break
        if not placed:
            line_groups.append([seg])

    traced_walls: list[Polyline] = []
    traced_portals: list[tuple[Point, Point]] = []
    junctions: dict[int, list[tuple[float, Point]]] = {i: [] for i in range(len(bands))}
    consumed: set[Segment] = set()

    for grp in line_groups:
        tot_len = sum(math.dist(*s) for s in grp)
        if tot_len < 1.5:
            continue
        lengths = [math.dist(*s) for s in grp]
        angs = [math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi for a, b in grp]
        mean_ang = (
            math.atan2(
                sum(L * math.sin(2 * a) for L, a in zip(lengths, angs, strict=True)),
                sum(L * math.cos(2 * a) for L, a in zip(lengths, angs, strict=True)),
            )
            / 2
        )
        ux, uy = math.cos(mean_ang), math.sin(mean_ang)
        nx, ny = -uy, ux
        mx = sum(L * (a[0] + b[0]) / 2 for L, (a, b) in zip(lengths, grp, strict=True)) / tot_len
        my = sum(L * (a[1] + b[1]) / 2 for L, (a, b) in zip(lengths, grp, strict=True)) / tot_len

        ts_seed: list[tuple[float, float]] = []
        ws_seed: list[float] = []
        grp_raw: list[Segment] = []
        for b in non_ring:
            (x1, y1), (x2, y2) = b.centreline
            ang = math.atan2(y2 - y1, x2 - x1) % math.pi
            da = abs(ang - mean_ang)
            if min(da, math.pi - da) <= math.radians(5):
                perp = max(
                    abs((x1 - mx) * nx + (y1 - my) * ny),
                    abs((x2 - mx) * nx + (y2 - my) * ny),
                )
                if perp <= 0.25:
                    t1 = (x1 - mx) * ux + (y1 - my) * uy
                    t2 = (x2 - mx) * ux + (y2 - my) * uy
                    ts_seed.append((min(t1, t2), max(t1, t2)))
                    ws_seed.append(b.thickness)
                    grp_raw.append(b.centreline)
        if not ts_seed:
            continue
        bw = float(np.median(ws_seed))
        seed_lo = min(a for a, _ in ts_seed)
        seed_hi = max(b for _, b in ts_seed)

        # Find a curved band that this straight wall line intersects around its seed
        anchor_idx: int | None = None
        t_lo = t_hi = 0.0
        for idx_b, band in enumerate(bands):
            dx0, dy0 = mx - band.cx, my - band.cy
            b_coef = 2 * (dx0 * ux + dy0 * uy)
            c_coef = dx0 * dx0 + dy0 * dy0 - band.r_mid * band.r_mid
            disc = b_coef * b_coef - 4 * c_coef
            if disc <= 0:
                continue
            r0 = (-b_coef - math.sqrt(disc)) / 2
            r1 = (-b_coef + math.sqrt(disc)) / 2
            if seed_hi >= r0 - 0.5 and seed_lo <= r1 + 0.5:
                anchor_idx = idx_b
                t_lo, t_hi = r0, r1
                break
        if anchor_idx is None:
            continue

        seed_samples = []
        for t0, t1 in ts_seed:
            for t in np.arange(t0, t1, 0.05):
                ix, iy = int(round((mx + ux * float(t)) * g)), int(round((my + uy * float(t)) * g))
                if 0 <= ix < w and 0 <= iy < h:
                    seed_samples.append(lab[iy, ix])
        if not seed_samples:
            continue
        band_med = np.median(np.asarray(seed_samples), axis=0)

        ts = np.arange(t_lo, t_hi + 1e-6, 0.05)
        offs = (-bw / 3, 0.0, bw / 3)
        out_off = bw / 2 + 0.15
        on_band = np.zeros(len(ts), dtype=bool)
        for idx_t, t_val in enumerate(ts):
            t = float(t_val)
            px, py = mx + ux * t, my + uy * t
            cols = []
            for o in offs:
                ix, iy = int(round((px + nx * o) * g)), int(round((py + ny * o) * g))
                if 0 <= ix < w and 0 <= iy < h:
                    cols.append(lab[iy, ix])
            if len(cols) < 3:
                continue
            arr = np.asarray(cols)
            d_med = float(np.linalg.norm(arr - band_med[None, :], axis=-1).mean())
            side_diffs = []
            for sgn in (-1.0, 1.0):
                ix = int(round((px + nx * sgn * out_off) * g))
                iy = int(round((py + ny * sgn * out_off) * g))
                if 0 <= ix < w and 0 <= iy < h:
                    side_diffs.append(float(np.linalg.norm(arr.mean(axis=0) - lab[iy, ix])))
            if d_med < 16.0 and max(side_diffs, default=0.0) > 12.0:
                on_band[idx_t] = True

        # Bridge tiny gaps (< BRIDGE_GAP)
        i = 0
        while i < len(on_band):
            if not on_band[i]:
                j = i
                while j < len(on_band) and not on_band[j]:
                    j += 1
                if i > 0 and j < len(on_band) and (j - i) * 0.05 < BRIDGE_GAP:
                    on_band[i:j] = True
                i = j
            else:
                i += 1

        runs: list[tuple[float, float]] = []
        i = 0
        while i < len(on_band):
            if on_band[i]:
                j = i
                while j < len(on_band) and on_band[j]:
                    j += 1
                ta, tb = float(ts[i]), float(ts[j - 1])
                if tb - ta >= 0.4:
                    if abs(ta - t_lo) < 0.6:
                        ta = t_lo
                    if abs(tb - t_hi) < 0.6:
                        tb = t_hi
                    runs.append((ta, tb))
                i = j
            else:
                i += 1

        if not runs:
            continue
        band = bands[anchor_idx]
        consumed.update(grp_raw)
        for ta, tb in runs:
            pa = _pt(mx + ux * ta, my + uy * ta)
            pb = _pt(mx + ux * tb, my + uy * tb)
            traced_walls.append([pa, pb])
            for t_end, p_end in ((ta, pa), (tb, pb)):
                if t_end in (t_lo, t_hi):
                    deg = math.degrees(math.atan2(p_end[1] - band.cy, p_end[0] - band.cx)) % 360.0
                    junctions[anchor_idx].append((deg, p_end))
        for (_, prev_b), (next_a, _) in zip(runs, runs[1:], strict=False):
            gap = next_a - prev_b
            if MIN_GAP_PORTAL <= gap <= MAX_GAP_PORTAL:
                pa = _pt(mx + ux * prev_b, my + uy * prev_b)
                pb = _pt(mx + ux * next_a, my + uy * next_a)
                traced_portals.append((pa, pb))

    # Keep separate connected multi-wall straight buildings; suppress isolated scenery strokes
    remaining = [b for b in non_ring if b.centreline not in consumed]
    extra_structural: list[Polyline] = []
    extra_outlines: list[Polyline] = []
    if remaining:
        rem_struct, rem_outlines = clean_walls(remaining, width_g, height_g, None)
        for comp in connected_components(rem_struct):
            comp_len = sum(
                math.dist(a, b) for line in comp for a, b in zip(line, line[1:], strict=False)
            )
            if comp_len >= MIN_BUILDING_LENGTH and _has_corner(comp):
                extra_structural.extend(comp)
        for outline in rem_outlines:
            # Keep closed object outlines only if inside a curved enclosure
            ox = sum(p[0] for p in outline) / len(outline)
            oy = sum(p[1] for p in outline) / len(outline)
            if any(math.hypot(ox - b.cx, oy - b.cy) < b.r_in for b in bands):
                extra_outlines.append(outline)

    return traced_walls + extra_structural, extra_outlines, traced_portals, junctions


def detect_curved_walls(
    rgb: np.ndarray, ppg: float, straight_bands: list[WallBand]
) -> CurvedWallResult | None:
    """Detect concentric curved wall bands plus traced straight walls and gap portals.

    Returns None when no well-supported concentric curved wall bands exist.
    """
    bands, work = _find_curved_bands(rgb, ppg)
    if not bands or work is None:
        return None
    lab, gx, gy, g = work.lab, work.gx, work.gy, work.ppg

    height_g, width_g = rgb.shape[0] / ppg, rgb.shape[1] / ppg
    straight_walls, outlines, straight_portals, junctions = _trace_straight_walls(
        lab, g, width_g, height_g, bands, straight_bands
    )

    ring_walls: list[Polyline] = []
    ring_portals: list[tuple[Point, Point]] = []
    for idx, band in enumerate(bands):
        arcs, portals = _extract_ring_runs(lab, gx, gy, g, band)
        ring_walls.extend(_build_ring_polylines(band, arcs, junctions.get(idx, [])))
        ring_portals.extend(portals)

    return CurvedWallResult(
        structural_walls=ring_walls + straight_walls,
        object_outlines=outlines,
        gap_portals=ring_portals + straight_portals,
    )
