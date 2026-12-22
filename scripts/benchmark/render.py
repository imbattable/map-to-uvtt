"""Overlay rendering for benchmark review.

All overlays for a case share the battlemat's exact pixel extent, confirmed grid
scale, and bottom legend bar so switching between input, answer key, and drafts
never shifts the image.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from scripts.benchmark.geometry import collect_blocking_segments
from scripts.benchmark.geometry import to_px as _to_px
from scripts.benchmark.visibility import (
    PaintedFace,
    VisibilityProbe,
    compute_visibility_polygon,
    evaluate_visibility_probe,
    fog_viewpoint_slug,
)

OVERLAY_COLORS: dict[str, tuple[int, int, int]] = {
    "structural_wall": (0, 230, 255),
    "object_outline": (255, 165, 0),
    "portal": (255, 50, 220),
    "light": (255, 240, 0),
    "defect": (255, 40, 40),
    "probe_marker": (0, 255, 130),
}

FOG_SIMULATION_DISCLAIMER = "Line-of-sight simulation (not a VTT screenshot)"

LEGEND_HEIGHT = 64
_LEGEND_BG = (20, 24, 32)
_LEGEND_TEXT = (235, 240, 245)
_LABEL_TEXT = (245, 248, 250)
_CASING = (15, 18, 24)
_FOG_BG = np.array([10, 12, 18], dtype=np.float32)
_FOG_KEEP = 0.12
_VIEWPOINT_COLOR = (80, 220, 255)
_FACE_COLOR = (255, 215, 80)
_FOG_SWATCH_COLOR = (30, 35, 48)
_LEGEND_ROWS = (
    (
        ("structural_wall", "Structural wall"),
        ("object_outline", "Object outline"),
        ("portal", "Portal"),
    ),
    (
        ("light", "Light"),
        ("defect", "Failed probe"),
        ("probe_marker", "Hit / gap"),
    ),
)


def _draw_polylines(
    draw: ImageDraw.ImageDraw,
    lines: list[Any],
    ppg: float,
    color: tuple[int, int, int],
    width: int,
) -> None:
    for line in lines:
        if len(line) < 2:
            continue
        pts = [_to_px(p, ppg) for p in line]
        draw.line(pts, fill=_CASING, width=width + 2, joint="curve")
    for line in lines:
        if len(line) < 2:
            continue
        pts = [_to_px(p, ppg) for p in line]
        draw.line(pts, fill=color, width=width, joint="curve")


def _draw_portals(
    draw: ImageDraw.ImageDraw,
    portals: list[dict[str, Any]],
    ppg: float,
    width: int,
) -> None:
    color = OVERLAY_COLORS["portal"]
    radius = max(3, width)
    for portal in portals:
        a, b = _to_px(portal["bounds"][0], ppg), _to_px(portal["bounds"][1], ppg)
        draw.line([a, b], fill=_CASING, width=width + 3)
        draw.line([a, b], fill=color, width=width + 1)
        for cx, cy in (a, b):
            draw.ellipse(
                (cx - radius, cy - radius, cx + radius, cy + radius),
                fill=color,
                outline=_CASING,
                width=1,
            )


def _draw_lights(
    draw: ImageDraw.ImageDraw,
    lights: list[dict[str, Any]],
    ppg: float,
) -> None:
    color = OVERLAY_COLORS["light"]
    radius = max(4, round(ppg * 0.14))
    for light in lights:
        cx, cy = _to_px(light["position"], ppg)
        draw.ellipse(
            (cx - radius - 1, cy - radius - 1, cx + radius + 1, cy + radius + 1),
            fill=_CASING,
        )
        draw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            fill=color,
            outline=_CASING,
            width=1,
        )


def _draw_sight_defect(
    draw: ImageDraw.ImageDraw,
    probe: dict[str, Any],
    ppg: float,
    width: int,
    colors: dict[str, tuple[int, int, int]],
) -> None:
    defect = colors["defect"]
    marker = colors["probe_marker"]
    end_r = max(3, width)
    hit_r = max(5, width + 2)
    a = _to_px(probe["from"], ppg)
    b = _to_px(probe["to"], ppg)
    draw.line([a, b], fill=_CASING, width=width + 3)
    draw.line([a, b], fill=defect, width=width + 1)
    for cx, cy in (a, b):
        draw.ellipse(
            (cx - end_r, cy - end_r, cx + end_r, cy + end_r),
            fill=defect,
            outline=_CASING,
            width=1,
        )
    evidence = probe.get("evidence") or {}
    intersections = evidence.get("intersections") or []
    if intersections:
        for pt in intersections:
            cx, cy = _to_px(pt, ppg)
            draw.ellipse(
                (cx - hit_r - 1, cy - hit_r - 1, cx + hit_r + 1, cy + hit_r + 1),
                fill=_CASING,
            )
            draw.ellipse(
                (cx - hit_r, cy - hit_r, cx + hit_r, cy + hit_r),
                fill=marker,
                outline=_CASING,
                width=1,
            )
        return
    gap_ends = evidence.get("gap_endpoints")
    if gap_ends and len(gap_ends) == 2:
        ga, gb = _to_px(gap_ends[0], ppg), _to_px(gap_ends[1], ppg)
        draw.line([ga, gb], fill=_CASING, width=width + 3)
        draw.line([ga, gb], fill=marker, width=width + 1)
        for cx, cy in (ga, gb):
            draw.ellipse(
                (cx - end_r, cy - end_r, cx + end_r, cy + end_r),
                fill=marker,
                outline=_CASING,
                width=1,
            )
        return
    nearest_pt = evidence.get("nearest_blocker_point")
    sight_pt = evidence.get("sight_point")
    if nearest_pt and sight_pt:
        sa, sb = _to_px(sight_pt, ppg), _to_px(nearest_pt, ppg)
        draw.line([sa, sb], fill=_CASING, width=width + 2)
        draw.line([sa, sb], fill=marker, width=width)


def _draw_label(draw: ImageDraw.ImageDraw, x: int, y: int, text: str) -> None:
    box = draw.textbbox((x, y), text)
    pad = 2
    draw.rectangle((box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad), fill=_CASING)
    draw.text((x, y), text, fill=_LABEL_TEXT)


def _draw_enclosure_defect(
    draw: ImageDraw.ImageDraw,
    probe: dict[str, Any],
    ppg: float,
    width: int,
    colors: dict[str, tuple[int, int, int]],
) -> None:
    """Render a failed enclosure probe's witness path or obstruction evidence on an overlay."""
    defect = colors["defect"]
    marker = colors["probe_marker"]
    end_r = max(3, width)
    hit_r = max(5, width + 2)
    evidence = probe.get("evidence") or {}
    witness = evidence.get("witness_path")

    if witness and len(witness) >= 2:
        pts = [_to_px(pt, ppg) for pt in witness]
        draw.line(pts, fill=_CASING, width=width + 3, joint="curve")
        draw.line(pts, fill=defect, width=width + 1, joint="curve")
        for cx, cy in (pts[0], pts[-1]):
            draw.ellipse(
                (cx - end_r, cy - end_r, cx + end_r, cy + end_r),
                fill=defect,
                outline=_CASING,
                width=1,
            )
        return

    a = _to_px(probe["from"], ppg)
    b = _to_px(probe["to"], ppg)
    draw.line([a, b], fill=_CASING, width=width + 3)
    draw.line([a, b], fill=defect, width=width + 1)
    for cx, cy in (a, b):
        draw.ellipse(
            (cx - end_r, cy - end_r, cx + end_r, cy + end_r),
            fill=defect,
            outline=_CASING,
            width=1,
        )

    obs_seg = evidence.get("obstruction_segment")
    if obs_seg and len(obs_seg) == 2:
        sa, sb = _to_px(obs_seg[0], ppg), _to_px(obs_seg[1], ppg)
        draw.line([sa, sb], fill=_CASING, width=width + 3)
        draw.line([sa, sb], fill=marker, width=width + 1)

    obs_pt = evidence.get("obstruction_point")
    if obs_pt and len(obs_pt) == 2:
        cx, cy = _to_px(obs_pt, ppg)
        draw.ellipse(
            (cx - hit_r - 1, cy - hit_r - 1, cx + hit_r + 1, cy + hit_r + 1),
            fill=_CASING,
        )
        draw.ellipse(
            (cx - hit_r, cy - hit_r, cx + hit_r, cy + hit_r),
            fill=marker,
            outline=_CASING,
            width=1,
        )


def _draw_portal_probe_defect(
    draw: ImageDraw.ImageDraw,
    probe: dict[str, Any],
    ppg: float,
    width: int,
    colors: dict[str, tuple[int, int, int]],
) -> None:
    """Draw failed portal endpoints, measured gap distances, and obstructed crossings."""
    defect = colors["defect"]
    marker = colors["probe_marker"]
    end_r = max(3, width)
    hit_r = max(5, width + 2)

    evidence = probe.get("evidence") or {}
    portal_present = bool(evidence.get("portal_present", True))
    closed_ok = bool((evidence.get("closed") or {}).get("passed", True))
    open_info = evidence.get("open") or {}
    open_ok = bool(open_info.get("passed", True))

    if not portal_present or not closed_ok or not open_ok:
        a = _to_px(probe["from"], ppg)
        b = _to_px(probe["to"], ppg)
        draw.line([a, b], fill=_CASING, width=width + 3)
        draw.line([a, b], fill=defect, width=width + 1)
        for cx, cy in (a, b):
            draw.ellipse(
                (cx - end_r, cy - end_r, cx + end_r, cy + end_r),
                fill=defect,
                outline=_CASING,
                width=1,
            )
        for pt in open_info.get("intersections") or []:
            cx, cy = _to_px(pt, ppg)
            draw.ellipse(
                (cx - hit_r - 1, cy - hit_r - 1, cx + hit_r + 1, cy + hit_r + 1),
                fill=_CASING,
            )
            draw.ellipse(
                (cx - hit_r, cy - hit_r, cx + hit_r, cy + hit_r),
                fill=marker,
                outline=_CASING,
                width=1,
            )
        if not portal_present:
            mx, my = (a[0] + b[0]) // 2 + 6, (a[1] + b[1]) // 2 - 6
            _draw_label(draw, mx, my, "missing")

    for ep in evidence.get("failed_endpoints") or []:
        px, py = _to_px(ep["point"], ppg)
        wall_pt = ep.get("nearest_wall_point")
        if wall_pt is not None:
            wx, wy = _to_px(wall_pt, ppg)
            draw.line([(px, py), (wx, wy)], fill=_CASING, width=width + 3)
            draw.line([(px, py), (wx, wy)], fill=marker, width=width + 1)
            draw.ellipse(
                (wx - end_r, wy - end_r, wx + end_r, wy + end_r),
                fill=marker,
                outline=_CASING,
                width=1,
            )
        draw.ellipse(
            (px - hit_r - 1, py - hit_r - 1, px + hit_r + 1, py + hit_r + 1),
            fill=_CASING,
        )
        draw.ellipse(
            (px - hit_r, py - hit_r, px + hit_r, py + hit_r),
            fill=defect,
            outline=_CASING,
            width=1,
        )
        dist = ep.get("distance")
        if isinstance(dist, (int, float)):
            _draw_label(draw, px + hit_r + 3, py - hit_r - 4, f"{dist:.3f}g")


_DefectDrawer = Callable[
    [ImageDraw.ImageDraw, dict[str, Any], float, int, dict[str, tuple[int, int, int]]], None
]
_DEFECT_DRAWERS: dict[str, _DefectDrawer] = {
    "sight": _draw_sight_defect,
    "enclosure": _draw_enclosure_defect,
    "portal": _draw_portal_probe_defect,
}


def _draw_probe_defects(
    draw: ImageDraw.ImageDraw,
    probes: list[dict[str, Any]],
    ppg: float,
    width: int,
) -> None:
    for probe in probes:
        if probe.get("passed", True):
            continue
        kind = probe.get("kind")
        drawer = _DEFECT_DRAWERS.get(kind) if isinstance(kind, str) else None
        if drawer is not None:
            drawer(draw, probe, ppg, width, OVERLAY_COLORS)


def _draw_legend(draw: ImageDraw.ImageDraw, width: int, map_height: int, caption: str) -> None:
    y0 = map_height
    draw.rectangle((0, y0, width, y0 + LEGEND_HEIGHT), fill=_LEGEND_BG)
    draw.line([(0, y0), (width, y0)], fill=(70, 80, 95), width=1)
    draw.text((10, y0 + 5), caption, fill=_LEGEND_TEXT)

    for row_idx, row in enumerate(_LEGEND_ROWS):
        x = 10
        y = y0 + 23 + row_idx * 19
        for key, name in row:
            swatch = OVERLAY_COLORS[key]
            draw.rectangle((x, y, x + 12, y + 12), fill=swatch, outline=(255, 255, 255), width=1)
            draw.text((x + 16, y), name, fill=_LEGEND_TEXT)
            x += 16 + len(name) * 6 + 10


def render_overlay(
    rgb: np.ndarray,
    *,
    ppg: float,
    caption: str,
    structural_walls: list[Any] = (),  # type: ignore[assignment]
    object_outlines: list[Any] = (),  # type: ignore[assignment]
    portals: list[dict[str, Any]] = (),  # type: ignore[assignment]
    lights: list[dict[str, Any]] = (),  # type: ignore[assignment]
    probes: list[dict[str, Any]] = (),  # type: ignore[assignment]
) -> Image.Image:
    height, width = rgb.shape[:2]
    canvas = Image.new("RGB", (width, height + LEGEND_HEIGHT), _LEGEND_BG)
    canvas.paste(Image.fromarray(rgb), (0, 0))
    draw = ImageDraw.Draw(canvas)
    stroke = max(3, round(ppg * 0.06))
    if structural_walls:
        _draw_polylines(draw, structural_walls, ppg, OVERLAY_COLORS["structural_wall"], stroke)
    if object_outlines:
        _draw_polylines(draw, object_outlines, ppg, OVERLAY_COLORS["object_outline"], stroke)
    if portals:
        _draw_portals(draw, portals, ppg, stroke)
    if lights:
        _draw_lights(draw, lights, ppg)
    if probes:
        _draw_probe_defects(draw, probes, ppg, stroke)
    _draw_legend(draw, width, height, caption)
    return canvas


def render_case_overlays(
    case_dir: Path,
    rgb: np.ndarray,
    geometry: dict[str, Any],
) -> None:
    ppg = float(geometry["confirmed_grid"]["pixels_per_grid"])
    case_id = geometry["case_id"]
    auto = geometry["auto_strategy"]
    grid_text = f"grid {ppg:g} px"

    render_overlay(
        rgb,
        ppg=ppg,
        caption=f"{case_id} | input battlemat | {grid_text}",
    ).save(case_dir / "input.png")

    key_data = geometry["key"]
    render_overlay(
        rgb,
        ppg=ppg,
        caption=f"{case_id} | answer key | {grid_text}",
        structural_walls=key_data["structural_walls"],
        object_outlines=key_data["object_outlines"],
        portals=key_data["portals"],
        lights=key_data["lights"],
        probes=key_data.get("probes", ()),
    ).save(case_dir / "key.png")

    for strategy_name, strat_data in geometry["strategies"].items():
        tag = " (auto)" if strategy_name == auto else ""
        render_overlay(
            rgb,
            ppg=ppg,
            caption=f"{case_id} | {strategy_name}{tag} | {grid_text}",
            structural_walls=strat_data["structural_walls"],
            object_outlines=strat_data["object_outlines"],
            portals=strat_data["portals"],
            lights=geometry["lights"],
            probes=strat_data.get("probes", ()),
        ).save(case_dir / f"{strategy_name}.png")


def _draw_fog_walls_and_portals(
    draw: ImageDraw.ImageDraw,
    structural_walls: list[Any],
    portals: list[dict[str, Any]],
    ppg: float,
    width: int,
) -> None:
    _draw_polylines(draw, structural_walls, ppg, OVERLAY_COLORS["structural_wall"], width)

    portal_color = OVERLAY_COLORS["portal"]
    radius = max(3, width)
    for portal in portals:
        raw_a, raw_b = (
            (portal["bounds"][0], portal["bounds"][1])
            if "bounds" in portal
            else (portal["a"], portal["b"])
        )
        a, b = _to_px(raw_a, ppg), _to_px(raw_b, ppg)
        draw.line([a, b], fill=_CASING, width=width + 3)
        draw.line([a, b], fill=portal_color, width=width + 1)
        for cx, cy in (a, b):
            draw.ellipse(
                (cx - radius, cy - radius, cx + radius, cy + radius),
                fill=portal_color,
                outline=_CASING,
                width=1,
            )


def _draw_face_outlines(
    draw: ImageDraw.ImageDraw,
    faces: tuple[PaintedFace, ...],
    ppg: float,
) -> None:
    for face in faces:
        x0, y0 = _to_px(face.start, ppg)
        x1, y1 = _to_px(face.end, ppg)
        if x0 == x1 or y0 == y1:
            draw.line([(x0, y0), (x1, y1)], fill=_FACE_COLOR, width=2)
        else:
            box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            draw.rectangle(box, outline=_FACE_COLOR, width=2)


def _draw_failed_visibility_markers(
    draw: ImageDraw.ImageDraw,
    probe: VisibilityProbe,
    probe_result: dict[str, Any],
    ppg: float,
    stroke: int,
) -> None:
    evidence = probe_result.get("evidence") or {}
    vp_px = _to_px(probe.viewpoint, ppg)
    defect = OVERLAY_COLORS["defect"]
    marker = OVERLAY_COLORS["probe_marker"]
    sample_r = max(3, stroke)
    hit_r = max(4, stroke + 1)

    if not evidence.get("face_passed", True):
        for item in evidence.get("failed_face_samples") or []:
            pt_px = _to_px(item["point"], ppg)
            draw.line([vp_px, pt_px], fill=defect, width=max(1, stroke - 1))
            cx, cy = pt_px
            draw.ellipse(
                (cx - sample_r, cy - sample_r, cx + sample_r, cy + sample_r),
                fill=defect,
                outline=_CASING,
                width=1,
            )
            hit = item.get("first_intersection")
            if hit is not None:
                hx, hy = _to_px(hit, ppg)
                draw.ellipse(
                    (hx - hit_r, hy - hit_r, hx + hit_r, hy + hit_r),
                    fill=marker,
                    outline=_CASING,
                    width=1,
                )

    if not evidence.get("beyond_passed", True):
        for item in evidence.get("beyond_results") or []:
            if item.get("hidden", True):
                continue
            pt_px = _to_px(item["point"], ppg)
            draw.line([vp_px, pt_px], fill=_CASING, width=stroke + 2)
            draw.line([vp_px, pt_px], fill=defect, width=stroke)
            cx, cy = pt_px
            draw.ellipse(
                (cx - hit_r, cy - hit_r, cx + hit_r, cy + hit_r),
                fill=defect,
                outline=_CASING,
                width=1,
            )

    vr = max(5, stroke + 2)
    vx, vy = vp_px
    draw.ellipse((vx - vr - 1, vy - vr - 1, vx + vr + 1, vy + vr + 1), fill=_CASING)
    draw.ellipse(
        (vx - vr, vy - vr, vx + vr, vy + vr), fill=_VIEWPOINT_COLOR, outline=_CASING, width=1
    )


def _draw_fog_legend(
    draw: ImageDraw.ImageDraw,
    width: int,
    map_height: int,
    caption: str,
) -> None:
    y0 = map_height
    draw.rectangle((0, y0, width, y0 + LEGEND_HEIGHT), fill=_LEGEND_BG)
    draw.line([(0, y0), (width, y0)], fill=(70, 80, 95), width=1)
    draw.text((10, y0 + 5), f"{caption} | {FOG_SIMULATION_DISCLAIMER}", fill=_LEGEND_TEXT)

    rows = (
        (
            (_FOG_SWATCH_COLOR, "Fog mask (hidden)"),
            (OVERLAY_COLORS["structural_wall"], "Structural wall"),
            (OVERLAY_COLORS["portal"], "Portal"),
        ),
        (
            (_VIEWPOINT_COLOR, "Viewpoint"),
            (_FACE_COLOR, "Painted face"),
            (OVERLAY_COLORS["defect"], "Failed sample / sight line"),
        ),
    )
    for row_idx, row in enumerate(rows):
        x = 10
        y = y0 + 23 + row_idx * 19
        for swatch, text in row:
            draw.rectangle((x, y, x + 12, y + 12), fill=swatch, outline=(255, 255, 255), width=1)
            draw.text((x + 16, y), text, fill=_LEGEND_TEXT)
            x += 16 + len(text) * 6 + 10


def render_fog_preview(
    rgb: np.ndarray,
    *,
    ppg: float,
    map_size: tuple[float, float],
    caption: str,
    probe: VisibilityProbe,
    probe_result: dict[str, Any],
    structural_walls: list[Any],
    portals: list[dict[str, Any]],
) -> Image.Image:
    """Render one line-of-sight fog preview with exact battlemat alignment and legend."""
    height, width = rgb.shape[:2]
    segments = collect_blocking_segments(structural_walls, portals, probe.portals)
    poly = compute_visibility_polygon(probe.viewpoint, segments, map_size)

    mask_img = Image.new("L", (width, height), 0)
    if len(poly) >= 3:
        px_poly = [_to_px(pt, ppg) for pt in poly]
        ImageDraw.Draw(mask_img).polygon(px_poly, fill=255)
    visible_mask = np.asarray(mask_img) > 0

    dimmed = np.clip(
        rgb.astype(np.float32) * _FOG_KEEP + _FOG_BG * (1.0 - _FOG_KEEP), 0, 255
    ).astype(np.uint8)
    composited = np.where(visible_mask[..., None], rgb, dimmed)

    canvas = Image.new("RGB", (width, height + LEGEND_HEIGHT), _LEGEND_BG)
    canvas.paste(Image.fromarray(composited), (0, 0))
    draw = ImageDraw.Draw(canvas)
    stroke = max(3, round(ppg * 0.06))

    _draw_face_outlines(draw, probe.faces, ppg)
    _draw_fog_walls_and_portals(draw, structural_walls, portals, ppg, stroke)
    _draw_failed_visibility_markers(draw, probe, probe_result, ppg, stroke)

    vis_frac = probe_result.get("evidence", {}).get("visible_fraction", 0.0)
    full_caption = f"{caption} | vp {probe.id} (portals: {probe.portals}, visible {vis_frac:.0%})"
    _draw_fog_legend(draw, width, height, full_caption)
    return canvas


def _find_probe_result(
    probe_results: list[dict[str, Any]],
    probe: VisibilityProbe,
    structural_walls: list[Any],
    portals: list[dict[str, Any]],
) -> dict[str, Any]:
    for entry in probe_results:
        if entry.get("id") == probe.id:
            return entry
    return evaluate_visibility_probe(probe, structural_walls, portals)


def render_case_fog_previews(
    case_dir: Path,
    rgb: np.ndarray,
    geometry: dict[str, Any],
    visibility_probes: list[VisibilityProbe],
) -> dict[str, Any]:
    """Save matched fog previews for key, Floor boundary and Paired edges for every viewpoint."""
    if not visibility_probes:
        return {
            "label": FOG_SIMULATION_DISCLAIMER,
            "status": "missing_viewpoints",
            "viewpoints": {},
        }

    ppg = float(geometry["confirmed_grid"]["pixels_per_grid"])
    map_size_raw = geometry["confirmed_grid"]["map_size"]
    map_size = (float(map_size_raw["x"]), float(map_size_raw["y"]))
    case_id = geometry["case_id"]
    auto = geometry["auto_strategy"]

    seen_slugs: dict[str, str] = {}
    viewpoints_artifacts: dict[str, dict[str, Any]] = {}
    for probe in visibility_probes:
        slug = fog_viewpoint_slug(probe.id)
        slug_key = slug.lower()
        if slug_key in seen_slugs:
            raise ValueError(
                f"Normalized fog folder collision for case {case_id!r}: "
                f"{seen_slugs[slug_key]!r} and {probe.id!r} both map to {slug!r}."
            )
        seen_slugs[slug_key] = probe.id
        vp_dir = case_dir / "fog" / slug
        vp_dir.mkdir(parents=True, exist_ok=True)

        key_data = geometry["key"]
        key_res = _find_probe_result(
            key_data.get("probes", []),
            probe,
            key_data["structural_walls"],
            key_data["portals"],
        )
        render_fog_preview(
            rgb,
            ppg=ppg,
            map_size=map_size,
            caption=f"{case_id} | answer key",
            probe=probe,
            probe_result=key_res,
            structural_walls=key_data["structural_walls"],
            portals=key_data["portals"],
        ).save(vp_dir / "key.png")

        vp_entry: dict[str, Any] = {
            "viewpoint": [probe.viewpoint[0], probe.viewpoint[1]],
            "portals": probe.portals,
            "key": f"{case_id}/fog/{slug}/key.png",
        }

        for strategy_name, strat_data in geometry["strategies"].items():
            tag = " (auto)" if strategy_name == auto else ""
            strat_res = _find_probe_result(
                strat_data.get("probes", []),
                probe,
                strat_data["structural_walls"],
                strat_data["portals"],
            )
            render_fog_preview(
                rgb,
                ppg=ppg,
                map_size=map_size,
                caption=f"{case_id} | {strategy_name}{tag}",
                probe=probe,
                probe_result=strat_res,
                structural_walls=strat_data["structural_walls"],
                portals=strat_data["portals"],
            ).save(vp_dir / f"{strategy_name}.png")
            vp_entry[strategy_name] = f"{case_id}/fog/{slug}/{strategy_name}.png"

        viewpoints_artifacts[probe.id] = vp_entry

    return {
        "label": FOG_SIMULATION_DISCLAIMER,
        "status": "rendered",
        "viewpoints": viewpoints_artifacts,
    }


def format_fog_report_lines(
    fog_by_case: dict[str, dict[str, Any]], *, indent: str = "  "
) -> list[str]:
    """Format explicit fog preview summary including any missing viewpoints."""
    if not fog_by_case:
        return []
    lines = ["", f"Fog previews ({FOG_SIMULATION_DISCLAIMER})"]
    for case_id, info in fog_by_case.items():
        if info.get("status") == "missing_viewpoints":
            lines.append(f"{indent}{case_id}: missing viewpoints (no visibility probes configured)")
        else:
            vp_ids = ", ".join(info.get("viewpoints", {}).keys())
            count = len(info.get("viewpoints", {}))
            lines.append(f"{indent}{case_id}: saved {count} viewpoint(s) ({vp_ids})")
    return lines
