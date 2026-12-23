"""Export validator: builds a UVTT file that satisfies the cross-importer checklist."""

import base64
import io
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from PIL import Image

Target = Literal["smoke", "foundry"]

FEET_PER_SQUARE = 5
MAX_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 67_000_000
MAX_EDGE = 11_000
AMBIENT_NOTE = "Ambient light is not read by Smoke & Spectre or Foundry."
FOUNDRY_NOTE = "Foundry import is untested."

Point = tuple[float, float]
Polyline = list[Point]


def target_notes(target: Target, windows: int = 0) -> list[str]:
    if target == "foundry":
        return [AMBIENT_NOTE, FOUNDRY_NOTE]
    if windows == 0:
        return [AMBIENT_NOTE]
    noun = (
        "1 window will import as an open door"
        if windows == 1
        else f"{windows} windows will import as open doors"
    )
    return [f"{noun}; use *Enable Window*", AMBIENT_NOTE]


class ExportBlocked(Exception):
    """The draft cannot be exported."""


@dataclass
class ExportResult:
    file: dict
    report: dict


def _clip_segment(a: Point, b: Point, w: float, h: float) -> tuple[Point, Point] | None:
    """Liang-Barsky clip of one segment to [0, w] x [0, h]."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, a[0]), (dx, w - a[0]), (-dy, a[1]), (dy, h - a[1])):
        if p == 0:
            if q < 0:
                return None
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    # Recalculating an unchanged end can split a continuous wall at a rounding error.
    return (
        a if t0 == 0 else (a[0] + t0 * dx, a[1] + t0 * dy),
        b if t1 == 1 else (a[0] + t1 * dx, a[1] + t1 * dy),
    )


def _clip_polyline(points: Polyline, w: float, h: float) -> list[Polyline]:
    pieces: list[Polyline] = []
    current: Polyline = []
    for a, b in zip(points, points[1:], strict=False):
        seg = _clip_segment(a, b, w, h)
        if seg is None or seg[0] == seg[1]:
            if len(current) > 1:
                pieces.append(current)
            current = []
            continue
        if current and current[-1] == seg[0]:
            current.append(seg[1])
        else:
            if len(current) > 1:
                pieces.append(current)
            current = [seg[0], seg[1]]
    if len(current) > 1:
        pieces.append(current)
    return pieces


def _clip_all(
    lines: Sequence[Sequence[Sequence[float]]], w: float, h: float
) -> tuple[list[Polyline], int]:
    out: list[Polyline] = []
    changed = 0
    for line in lines:
        pts = [(float(x), float(y)) for x, y in line]
        pieces = _clip_polyline(pts, w, h)
        if len(pieces) != 1 or pieces[0] != pts:
            changed += 1
        out.extend(pieces)
    return out, changed


def _uvtt_line(points: Polyline) -> list[dict]:
    return [{"x": _num(x), "y": _num(y)} for x, y in points]


def _num(value: float) -> float | int:
    return int(value) if float(value).is_integer() else value


def _uvtt_color(color: str) -> str:
    """Normalise to `ffRRGGBB` (lower case, opaque)."""
    return "ff" + color.lstrip("#").lower()[-6:]


def _export_lights(
    lights: Sequence[dict], feet_per_square: float = FEET_PER_SQUARE, target: Target = "smoke"
) -> tuple[list[dict], int]:
    """Return (UVTT lights, how many Smoke ranges were rounded to a whole number of feet)."""
    out: list[dict] = []
    rounded = 0
    for light in lights:
        if target == "foundry":
            written = _num(light["range"])
        else:
            feet = light["range"] * feet_per_square
            written = round(feet)
            rounded += written != feet
        x, y = light["position"]
        out.append(
            {
                "position": {"x": _num(x), "y": _num(y)},
                "range": written,
                "intensity": _num(light["intensity"]),
                "color": _uvtt_color(light["color"]),
                "shadows": bool(light["shadows"]),
            }
        )
    return out, rounded


def _uvtt_portals(portals: Sequence[dict], w: float, h: float) -> tuple[list[dict], int]:
    out: list[dict] = []
    changed = 0
    for portal in portals:
        a, b = ((float(x), float(y)) for x, y in portal["bounds"])
        clipped = _clip_segment(a, b, w, h)
        if clipped is None or clipped[0] == clipped[1]:
            changed += 1
            continue
        if clipped != (a, b):
            changed += 1
        (ax, ay), (bx, by) = clipped
        out.append(
            {
                "position": {"x": _num((ax + bx) / 2), "y": _num((ay + by) / 2)},
                "bounds": [{"x": _num(ax), "y": _num(ay)}, {"x": _num(bx), "y": _num(by)}],
                "rotation": math.atan2(by - ay, bx - ax),
                "closed": portal["closed"],
                "freestanding": portal["freestanding"],
            }
        )
    return out, changed


def _embed_image(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data)) as image:
        if image.format in ("PNG", "WEBP"):
            return data
        buf = io.BytesIO()
        image.convert("RGB").save(buf, format="WEBP", quality=90)
        return buf.getvalue()


def build_uvtt(
    *,
    image_data: bytes,
    width: int,
    height: int,
    pixels_per_grid: float,
    structural_walls: Sequence[Sequence[Sequence[float]]],
    object_outlines: Sequence[Sequence[Sequence[float]]],
    outlines_as_walls: bool = False,
    portals: Sequence[dict] = (),
    lights: Sequence[dict] = (),
    target: Target = "smoke",
    feet_per_square: int = FEET_PER_SQUARE,
    baked_lighting: bool = True,
    ambient_light: str = "ffffffff",
) -> ExportResult:
    if outlines_as_walls:
        structural_walls = [*structural_walls, *object_outlines]
        object_outlines = []
    fixes: list[dict] = []
    ppg = round(pixels_per_grid)
    if ppg != pixels_per_grid:
        fixes.append({"fix": "pixels per grid rounded to a whole number", "count": 1})
    map_w, map_h = width / ppg, height / ppg

    walls, wall_changes = _clip_all(structural_walls, map_w, map_h)
    outlines, outline_changes = _clip_all(object_outlines, map_w, map_h)
    clipped = wall_changes + outline_changes
    uvtt_portals, portal_changes = _uvtt_portals(portals, map_w, map_h)
    clipped += portal_changes
    if clipped:
        fixes.append({"fix": "features clipped to the map rectangle", "count": clipped})
    if not walls and not outlines:
        raise ExportBlocked(
            "There are no walls: Smoke & Spectre rejects a file without walls. "
            "Add at least one structural wall or object outline."
        )

    uvtt_lights, rounded = _export_lights(lights, feet_per_square, target)
    if rounded:
        fixes.append({"fix": "light range rounded to a whole number of feet", "count": rounded})

    embedded = _embed_image(image_data)
    warnings = []
    if len(embedded) > MAX_BYTES:
        warnings.append(
            f"The image is {len(embedded) / 1024 / 1024:.1f} MB; importers may reject files over "
            f"{MAX_BYTES // 1024 // 1024} MB."
        )
    if width * height > MAX_PIXELS:
        warnings.append(
            f"The image is {width * height / 1e6:.1f} MP; importers may downscale over "
            f"{MAX_PIXELS // 1_000_000} MP."
        )
    if max(width, height) > MAX_EDGE:
        warnings.append(
            f"The image is {max(width, height)} px on its longest edge; "
            f"importers may downscale over {MAX_EDGE:,} px."
        )

    file = {
        "format": 0.3,
        "resolution": {
            "map_origin": {"x": 0, "y": 0},
            "map_size": {"x": _num(map_w), "y": _num(map_h)},
            "pixels_per_grid": ppg,
        },
        "line_of_sight": [_uvtt_line(w) for w in walls],
        "objects_line_of_sight": [_uvtt_line(o) for o in outlines],
        "portals": uvtt_portals,
        "lights": uvtt_lights,
        "environment": {"baked_lighting": baked_lighting, "ambient_light": ambient_light},
        "image": base64.b64encode(embedded).decode("ascii"),
    }
    report = {
        "counts": {
            "walls": len(walls),
            "object_outlines": len(outlines),
            "doors": sum(1 for p in uvtt_portals if p["closed"]),
            "windows": sum(1 for p in uvtt_portals if not p["closed"]),
            "lights": len(uvtt_lights),
        },
        "warnings": warnings,
        "fixes": fixes,
        "notes": target_notes(target, sum(1 for p in uvtt_portals if not p["closed"])),
    }
    return ExportResult(file, report)
