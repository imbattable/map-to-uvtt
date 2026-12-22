"""Thin outlined door leaves and glass across thicker painted wall bands."""

import cv2
import numpy as np

from enrich_uvtt.detection.common import Point, Polyline, Segment


def _join_jambs(walls: list[Polyline], spans: list[Segment]) -> None:
    # A thicker corner post stops both paired edges short. Only join two
    # perpendicular returns that lead directly to confirmed portals.
    posts: dict[Point, dict[int, tuple[Polyline, int]]] = {}
    for a, b in spans:
        axis = 0 if a[1] == b[1] else 1
        for line in walls:
            if line[0] == line[-1]:
                continue
            for i, j in ((0, 1), (-1, -2)):
                end, inner = line[i], line[j]
                if end[1 - axis] != a[1 - axis] or inner[1 - axis] != a[1 - axis]:
                    continue
                corner = (round(end[0]), round(end[1]))
                delta = corner[axis] - end[axis]
                if not 0 < abs(delta) <= 0.25:
                    continue
                jamb = b if delta > 0 else a
                if (
                    0 < (corner[axis] - jamb[axis]) * np.sign(delta) <= 2
                    and (inner[axis] - jamb[axis]) * delta <= 0
                ):
                    posts.setdefault(corner, {})[axis] = line, i
    for corner, returns in posts.items():
        if len(returns) == 2:
            for line, index in returns.values():
                line[index] = corner


def fit_jambs(walls: list[Polyline], spans: list[Segment]) -> tuple[list[Polyline], list[Segment]]:
    """Align short and overhanging collinear wall ends to the painted portal."""
    fitted = [line.copy() for line in walls]
    attached = []
    for a, b in spans:
        axis = 0 if a[1] == b[1] else 1
        # The leaf itself can be traced as an isolated wall starting at a
        # jamb. Keep the outward return, not the fragment inside the doorway.
        remnants = [
            line
            for line in fitted
            if all(p[1 - axis] == a[1 - axis] and a[axis] <= p[axis] <= b[axis] for p in line)
        ]
        for line in remnants:
            fitted.remove(line)
        traced = {p for line in remnants for p in line}
        nearest = {}
        for line in fitted:
            if line[0] == line[-1]:
                continue
            for i, j in ((0, 1), (-1, -2)):
                end, inner = line[i], line[j]
                offset = abs(end[1 - axis] - a[1 - axis])
                if offset > 0.25 or inner[1 - axis] != end[1 - axis]:
                    continue
                if inner[axis] < a[axis] and inner[axis] < end[axis] < b[axis]:
                    jamb, gap = a, a[axis] - end[axis]
                elif inner[axis] > b[axis] and a[axis] < end[axis] < inner[axis]:
                    jamb, gap = b, end[axis] - b[axis]
                else:
                    continue
                # When a traced leaf was the only attachment, reach across
                # one missing jamb cell plus up to half a wall band at a post.
                reach = 1.25 if jamb in traced and offset == 0 else 0.5
                distance = max(gap, 0) + offset
                if gap <= reach and (jamb not in nearest or distance < nearest[jamb][0]):
                    nearest[jamb] = distance, line, i
        # The lattice locates the portal along the wall, not its depth.
        # A leaf painted on one face may sit well off the centreline.
        bounds = {a: a, b: b}
        for jamb, (_, line, i) in nearest.items():
            projected = (jamb[0], line[i][1]) if axis == 0 else (line[i][0], jamb[1])
            line[i] = projected
            bounds[jamb] = projected
        attached.append((bounds[a], bounds[b]))
    _join_jambs(fitted, spans)
    return fitted, attached


def _outlined(strip: np.ndarray) -> bool:
    # Two ink strokes bracketing a lighter inset across most of a square.
    profile = strip[:, 22:98].mean(axis=1)
    dark = np.flatnonzero(profile < 32)
    if len(dark) < 2:
        return False
    # An inset handle on a continuous band leaves the same surface on both sides.
    sides = np.r_[0:3, 21:24]
    if all(
        np.abs(profile[sides] - edge[sides, :10].mean(axis=1)).mean() < 10
        for edge in (strip, strip[:, ::-1])
    ):
        return False
    return any(
        4 <= b - a <= 13 and profile[a + 1 : b].max() > max(profile[a], profile[b]) + 28
        for a in dark
        for b in dark
    )


def _jamb(strip: np.ndarray) -> float:
    # The thicker wall ends abruptly at the edge of the leaf.
    outer = strip[:, :10].mean()
    return outer - strip[:, 10:14].mean()


def painted_portals(rgb: np.ndarray, ppg: float, walls: list[Polyline]) -> list[Segment]:
    if ppg < 16:
        return []
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    found = []
    for axis in (0, 1):
        image = gray if axis == 0 else gray.T
        support = set()
        flanks = set()
        for wall in walls:
            for a, b in zip(wall, wall[1:], strict=False):
                y = round(a[1 - axis])
                if max(abs(p[1 - axis] - y) for p in (a, b)) > 0.25:
                    continue
                lo, hi = sorted((a[axis], b[axis]))
                if hi - lo >= 0.4:
                    support.update((y, x) for x in range(round(lo), round(hi) + 1))
                    flanks.update((y, x) for x in range(int(lo), int(np.ceil(hi))))
        cells = support | {(y, x - 1) for y, x in support}
        leaves = {}
        for y, x in sorted(cells):
            if (
                y < 1
                or x < 1
                or (y + 0.12) * ppg > image.shape[0]
                or (x + 1.1) * ppg > image.shape[1]
            ):
                continue
            roi = image[
                round((y - 0.12) * ppg) : round((y + 0.12) * ppg),
                round((x - 0.1) * ppg) : round((x + 1.1) * ppg),
            ]
            strip = cv2.resize(roi, (120, 24), interpolation=cv2.INTER_AREA)
            if _outlined(strip):
                leaves[y, x] = _jamb(strip), _jamb(strip[:, ::-1])
        for (y, x), (left, right) in leaves.items():
            if (y, x - 1) in leaves:
                continue
            end = x + 1
            if (y, end) in leaves:
                _, right = leaves[y, end]
                end += 1
            if (y, x) not in support or (y, end) not in support:
                continue
            # A centreline can end on the bar itself. Look for parallel
            # masonry beyond both jambs within one portal width.
            if not any((y, x - k - 1) in flanks for k in range(end - x)):
                continue
            if not any((y, end + k) in flanks for k in range(end - x)):
                continue
            if (y, end) not in leaves and min(left, right) > 0 and left + right > 60:
                found.append(((x, y), (end, y)) if axis == 0 else ((y, x), (y, end)))
    return found
