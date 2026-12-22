"""Painted wall visibility probes and line-of-sight polygon geometry for benchmark review.

Evaluates visibility of designated painted wall faces and hidden points beyond walls
in grid units, independently of answer-key wall F1 scores.
"""

import math
import re
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from scripts.benchmark.geometry import (
    EPS as _EPS,
)
from scripts.benchmark.geometry import (
    Point,
    collect_blocking_segments,
)
from scripts.benchmark.geometry import (
    parse_point as _parse_point,
)
from scripts.benchmark.geometry import (
    segment_intersection as _segment_intersection,
)

VisibilityPortalState = Literal["closed", "open"]

_VALID_PORTAL_STATES = frozenset({"closed", "open"})
_DEFAULT_SAMPLE_STEP = 0.25


@dataclass(frozen=True)
class PaintedFace:
    start: Point
    end: Point
    name: str = ""

    def definition_dict(self) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "from": [self.start[0], self.start[1]],
            "to": [self.end[0], self.end[1]],
        }
        if self.name:
            entry["name"] = self.name
        return entry


@dataclass(frozen=True)
class VisibilityProbe:
    id: str
    case: str
    kind: Literal["visibility"]
    viewpoint: Point
    portals: VisibilityPortalState
    faces: tuple[PaintedFace, ...]
    min_visible_fraction: float
    beyond: tuple[Point, ...]
    sample_step: float = _DEFAULT_SAMPLE_STEP
    note: str = ""

    def definition_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "viewpoint": [self.viewpoint[0], self.viewpoint[1]],
            "portals": self.portals,
            "faces": [face.definition_dict() for face in self.faces],
            "min_visible_fraction": self.min_visible_fraction,
            "beyond": [[pt[0], pt[1]] for pt in self.beyond],
            "sample_step": self.sample_step,
        }


def _parse_face(raw: Any, probe_id: str, index: int) -> PaintedFace:
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid face at index {index} for probe {probe_id!r}: expected object.")
    start = _parse_point(raw.get("from"), f"probe {probe_id!r} face[{index}] 'from'")
    end = _parse_point(raw.get("to"), f"probe {probe_id!r} face[{index}] 'to'")
    if math.dist(start, end) <= _EPS:
        raise ValueError(
            f"Invalid zero-size face at index {index} for probe {probe_id!r}: "
            "'from' and 'to' must differ."
        )
    name = raw.get("name", "")
    if not isinstance(name, str):
        raise ValueError(f"Invalid face name at index {index} for probe {probe_id!r}.")
    return PaintedFace(start=start, end=end, name=name)


def parse_visibility_probe(
    raw: dict[str, Any], probe_id: str, case_id: str, note: str
) -> VisibilityProbe:
    """Parse and validate a 'visibility' probe definition."""
    viewpoint = _parse_point(raw.get("viewpoint"), f"probe {probe_id!r} 'viewpoint'")

    portals = raw.get("portals")
    if portals not in _VALID_PORTAL_STATES:
        raise ValueError(
            f"Invalid portals state for probe {probe_id!r}: {portals!r} "
            "(expected explicit 'closed' or 'open' so key and drafts share portal states)."
        )

    raw_faces = raw.get("faces")
    if not isinstance(raw_faces, list) or not raw_faces:
        raise ValueError(f"Invalid faces for probe {probe_id!r}: must be a non-empty list.")
    faces = tuple(_parse_face(item, probe_id, i) for i, item in enumerate(raw_faces))

    raw_min = raw.get("min_visible_fraction")
    if isinstance(raw_min, bool) or not isinstance(raw_min, (int, float)):
        raise ValueError(
            f"Invalid min_visible_fraction for probe {probe_id!r}: expected number in [0, 1]."
        )
    min_visible = float(raw_min)
    if math.isnan(min_visible) or math.isinf(min_visible) or not (0.0 <= min_visible <= 1.0):
        raise ValueError(
            f"Invalid min_visible_fraction for probe {probe_id!r}: {raw_min!r} "
            "(expected number in [0, 1])."
        )

    raw_beyond = raw.get("beyond", [])
    if not isinstance(raw_beyond, list):
        raise ValueError(f"Invalid beyond points for probe {probe_id!r}: expected a list.")
    beyond = tuple(
        _parse_point(pt, f"probe {probe_id!r} beyond[{i}]") for i, pt in enumerate(raw_beyond)
    )

    raw_step = raw.get("sample_step", _DEFAULT_SAMPLE_STEP)
    if isinstance(raw_step, bool) or not isinstance(raw_step, (int, float)):
        raise ValueError(f"Invalid sample_step for probe {probe_id!r}: expected a positive number.")
    sample_step = float(raw_step)
    if math.isnan(sample_step) or math.isinf(sample_step) or sample_step <= 0.0:
        raise ValueError(f"Invalid sample_step for probe {probe_id!r}: {raw_step!r} (must be > 0).")

    return VisibilityProbe(
        id=probe_id,
        case=case_id,
        kind="visibility",
        viewpoint=viewpoint,
        portals=portals,
        faces=faces,
        min_visible_fraction=min_visible,
        beyond=beyond,
        sample_step=sample_step,
        note=note,
    )


def sample_face_points(face: PaintedFace, step: float) -> list[Point]:
    """Sample strictly interior grid-unit points across a painted face (1D segment or 2D box)."""
    x0, y0 = face.start
    x1, y1 = face.end
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)

    if dx <= _EPS or dy <= _EPS:
        length = math.hypot(x1 - x0, y1 - y0)
        count = max(1, math.ceil(length / step))
        return [
            (
                x0 + (x1 - x0) * ((i + 0.5) / count),
                y0 + (y1 - y0) * ((i + 0.5) / count),
            )
            for i in range(count)
        ]

    xmin, xmax = min(x0, x1), max(x0, x1)
    ymin, ymax = min(y0, y1), max(y0, y1)
    nx = max(1, math.ceil((xmax - xmin) / step))
    ny = max(1, math.ceil((ymax - ymin) / step))
    points: list[Point] = []
    for iy in range(ny):
        py = ymin + (ymax - ymin) * ((iy + 0.5) / ny)
        for ix in range(nx):
            px = xmin + (xmax - xmin) * ((ix + 0.5) / nx)
            points.append((px, py))
    return points


def _first_blocker(
    origin: Point, target: Point, segments: list[tuple[Point, Point]]
) -> Point | None:
    best_t = math.inf
    best_pt: Point | None = None
    for a, b in segments:
        hit = _segment_intersection(origin, target, a, b)
        if hit is not None and hit[0] < best_t:
            best_t, best_pt = hit
    return best_pt


def evaluate_visibility_probe(
    probe: VisibilityProbe,
    structural_walls: list[list[Point]],
    portals: list[dict[str, Any]],
) -> dict[str, Any]:
    """Measure painted wall face visibility and verify points beyond the wall remain hidden."""
    segments = collect_blocking_segments(structural_walls, portals, probe.portals)

    face_samples: list[Point] = []
    for face in probe.faces:
        face_samples.extend(sample_face_points(face, probe.sample_step))

    face_visible = 0
    failed_face_samples: list[dict[str, Any]] = []
    for pt in face_samples:
        hit = _first_blocker(probe.viewpoint, pt, segments)
        if hit is None:
            face_visible += 1
        else:
            failed_face_samples.append(
                {
                    "point": [pt[0], pt[1]],
                    "first_intersection": [hit[0], hit[1]],
                }
            )

    total_face = len(face_samples)
    visible_fraction = face_visible / total_face if total_face else 0.0
    face_passed = visible_fraction + _EPS >= probe.min_visible_fraction

    beyond_results: list[dict[str, Any]] = []
    beyond_hidden = 0
    for pt in probe.beyond:
        hit = _first_blocker(probe.viewpoint, pt, segments)
        is_hidden = hit is not None
        if is_hidden:
            beyond_hidden += 1
        beyond_results.append(
            {
                "point": [pt[0], pt[1]],
                "hidden": is_hidden,
                "first_intersection": [hit[0], hit[1]] if hit is not None else None,
            }
        )

    beyond_total = len(probe.beyond)
    beyond_leaked = beyond_total - beyond_hidden
    beyond_passed = beyond_leaked == 0
    passed = face_passed and beyond_passed

    if passed:
        actual = "pass"
        summary = (
            f"visible {visible_fraction:.1%} >= {probe.min_visible_fraction:.1%}; "
            f"beyond hidden ({beyond_hidden}/{beyond_total})"
        )
    elif not face_passed and not beyond_passed:
        actual = "hidden+leaked"
        summary = (
            f"wall hidden ({visible_fraction:.1%} < {probe.min_visible_fraction:.1%}) "
            f"and visibility leak beyond wall ({beyond_leaked}/{beyond_total} visible)"
        )
    elif not face_passed:
        actual = "hidden"
        summary = (
            f"wall hidden: visible {visible_fraction:.1%} < {probe.min_visible_fraction:.1%}; "
            f"beyond hidden ({beyond_hidden}/{beyond_total})"
        )
    else:
        actual = "leaked"
        summary = (
            f"visibility leak beyond wall: {beyond_leaked}/{beyond_total} visible; "
            f"face visible {visible_fraction:.1%} (min {probe.min_visible_fraction:.1%})"
        )

    return {
        **probe.definition_dict(),
        "actual": actual,
        "passed": passed,
        "summary": summary,
        "evidence": {
            "visible_fraction": visible_fraction,
            "min_visible_fraction": probe.min_visible_fraction,
            "face_passed": face_passed,
            "face_samples_total": total_face,
            "face_samples_visible": face_visible,
            "face_samples_hidden": total_face - face_visible,
            "failed_face_samples": failed_face_samples,
            "beyond_passed": beyond_passed,
            "beyond_total": beyond_total,
            "beyond_hidden": beyond_hidden,
            "beyond_leaked": beyond_leaked,
            "beyond_results": beyond_results,
        },
    }


def fog_viewpoint_slug(text: str) -> str:
    """Normalize a visibility probe ID to a filesystem-safe fog subfolder name."""
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("._-")
    return slug or "viewpoint"


def compute_visibility_polygon(
    viewpoint: Point,
    blocking_segments: list[tuple[Point, Point]],
    map_size: tuple[float, float],
) -> list[Point]:
    """Compute the 2D line-of-sight visibility polygon from viewpoint in grid units."""
    ox, oy = float(viewpoint[0]), float(viewpoint[1])
    map_w, map_h = float(map_size[0]), float(map_size[1])
    border: list[tuple[Point, Point]] = [
        ((0.0, 0.0), (map_w, 0.0)),
        ((map_w, 0.0), (map_w, map_h)),
        ((map_w, map_h), (0.0, map_h)),
        ((0.0, map_h), (0.0, 0.0)),
    ]
    all_segments = [*blocking_segments, *border]

    # Collect unique segment endpoints and any pairwise segment crossings as ray targets.
    targets: list[Point] = []
    for a, b in all_segments:
        targets.append(a)
        targets.append(b)
    n_seg = len(blocking_segments)
    for i in range(n_seg):
        a1, b1 = blocking_segments[i]
        min_x1, max_x1 = (a1[0], b1[0]) if a1[0] <= b1[0] else (b1[0], a1[0])
        min_y1, max_y1 = (a1[1], b1[1]) if a1[1] <= b1[1] else (b1[1], a1[1])
        for j in range(i + 1, n_seg):
            a2, b2 = blocking_segments[j]
            if (
                max(a2[0], b2[0]) < min_x1 - _EPS
                or min(a2[0], b2[0]) > max_x1 + _EPS
                or max(a2[1], b2[1]) < min_y1 - _EPS
                or min(a2[1], b2[1]) > max_y1 + _EPS
            ):
                continue
            hit = _segment_intersection(a1, b1, a2, b2)
            if hit is not None:
                targets.append(hit[1])

    angles_raw: list[float] = []
    for px, py in targets:
        dx, dy = px - ox, py - oy
        if dx * dx + dy * dy <= 1e-12:
            continue
        ang = math.atan2(dy, dx)
        angles_raw.extend((ang - 1e-5, ang, ang + 1e-5))

    if not angles_raw:
        return [(0.0, 0.0), (map_w, 0.0), (map_w, map_h), (0.0, map_h)]

    angles = np.sort(np.asarray(angles_raw, dtype=np.float64))
    # Deduplicate nearly identical angles.
    keep = np.empty(len(angles), dtype=bool)
    keep[0] = True
    keep[1:] = np.diff(angles) > 1e-8
    angles = angles[keep]

    ray_dx = np.cos(angles)[:, None]  # (R, 1)
    ray_dy = np.sin(angles)[:, None]

    seg_a = np.asarray([s[0] for s in all_segments], dtype=np.float64)  # (S, 2)
    seg_b = np.asarray([s[1] for s in all_segments], dtype=np.float64)
    seg_sx = (seg_b[:, 0] - seg_a[:, 0])[None, :]  # (1, S)
    seg_sy = (seg_b[:, 1] - seg_a[:, 1])[None, :]
    qpx = (seg_a[:, 0] - ox)[None, :]
    qpy = (seg_a[:, 1] - oy)[None, :]

    denom = ray_dx * seg_sy - ray_dy * seg_sx  # (R, S)
    valid = np.abs(denom) > 1e-12
    safe_denom = np.where(valid, denom, 1.0)
    t = (qpx * seg_sy - qpy * seg_sx) / safe_denom
    u = (qpx * ray_dy - qpy * ray_dx) / safe_denom

    hit_mask = valid & (t >= 0.0) & (u >= -1e-9) & (u <= 1.0 + 1e-9)
    t_masked = np.where(hit_mask, t, np.inf)
    t_min = np.min(t_masked, axis=1)

    poly: list[Point] = []
    for idx, dist in enumerate(t_min):
        if math.isfinite(float(dist)):
            poly.append(
                (ox + float(dist) * float(ray_dx[idx, 0]), oy + float(dist) * float(ray_dy[idx, 0]))
            )
    return poly
