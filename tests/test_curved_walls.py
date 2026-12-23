"""Focused regression tests for concentric curved wall bands, straight wall tracing,
gap portals, and rejection of spiral stairs and isolated scenery."""

import math

import cv2
import numpy as np
import pytest
from wall_geometry import node_degrees, ray_hits_walls

from map_to_uvtt.detection import detect_draft
from map_to_uvtt.detection.curved_walls import detect_curved_walls

PPG = 40


def _grass_bg(w_grid: int, h_grid: int) -> np.ndarray:
    """Non-void outdoor background with gentle colour variation so paired-edges is picked."""
    rng = np.random.default_rng(42)
    h, w = h_grid * PPG, w_grid * PPG
    base = np.zeros((h, w, 3), dtype=np.uint8)
    base[..., 0] = 85
    base[..., 1] = 100
    base[..., 2] = 45
    noise = rng.integers(-12, 13, size=(h, w, 3))
    return np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def _draw_tower_with_divider_and_portals() -> np.ndarray:
    """24x20 grid battlemat: circular stone tower (r=5, w=0.6) with a 1-grid window gap,
    a 2-grid double door gap, and an interior straight divider wall with a 1-grid door."""
    img = _grass_bg(24, 20)
    cx, cy = 10 * PPG, 10 * PPG
    r_mid = 5 * PPG
    wall_w = int(0.6 * PPG)  # 24 px

    # Wooden interior floor
    cv2.circle(img, (cx, cy), r_mid, (120, 82, 48), -1)

    # Thick dark stone ring with bevelled highlight so radial edges are clear
    cv2.circle(img, (cx, cy), r_mid, (52, 56, 62), wall_w)
    cv2.circle(img, (cx, cy), int(r_mid - wall_w / 2), (24, 26, 30), 2)
    cv2.circle(img, (cx, cy), int(r_mid + wall_w / 2), (24, 26, 30), 2)

    # Cut a 2-grid double door at the bottom (90 deg) and a 1-grid window at top-right (-30 deg)
    def cut_arc(deg_center: float, chord_grid: float) -> None:
        half_deg = math.degrees(math.asin(min(0.95, chord_grid / (2 * 5.0))))
        r_lo, r_hi = r_mid - wall_w, r_mid + wall_w
        angs = np.linspace(
            math.radians(deg_center - half_deg), math.radians(deg_center + half_deg), 12
        )
        outer = [
            (int(round(cx + r_hi * math.cos(a))), int(round(cy + r_hi * math.sin(a)))) for a in angs
        ]
        inner = [
            (int(round(cx + r_lo * math.cos(a))), int(round(cy + r_lo * math.sin(a))))
            for a in reversed(angs)
        ]
        cv2.fillPoly(img, [np.array(outer + inner, dtype=np.int32)], (120, 82, 48))

    cut_arc(90.0, 2.0)  # bottom double door
    cut_arc(-30.0, 1.0)  # top-right window

    # Straight vertical divider wall at x = 8.5 grid, running between top and bottom of ring
    dx = int(8.5 * PPG)
    half_chord = int(math.sqrt(5.0**2 - 1.5**2) * PPG)
    y_top, y_bot = cy - half_chord, cy + half_chord
    div_half = int(0.15 * PPG)
    cv2.rectangle(img, (dx - div_half, y_top), (dx + div_half, y_bot), (52, 56, 62), -1)
    cv2.line(img, (dx - div_half, y_top), (dx - div_half, y_bot), (24, 26, 30), 2)
    cv2.line(img, (dx + div_half, y_top), (dx + div_half, y_bot), (24, 26, 30), 2)

    # Cut a 1-grid doorway in the divider wall from y=12 to y=13
    cv2.rectangle(
        img,
        (dx - div_half - 2, 12 * PPG),
        (dx + div_half + 2, 13 * PPG),
        (120, 82, 48),
        -1,
    )
    return img


def _add_spiral_stairs(img: np.ndarray, cx_g: float, cy_g: float, r_g: float = 1.4) -> None:
    """Draw a spiral staircase with a thin outer rim and dense radial treads."""
    cx, cy = int(cx_g * PPG), int(cy_g * PPG)
    r = int(r_g * PPG)
    cv2.circle(img, (cx, cy), r, (72, 54, 40), -1)
    for k in range(18):
        ang = 2 * math.pi * k / 18
        x2 = int(cx + r * math.cos(ang))
        y2 = int(cy + r * math.sin(ang))
        cv2.line(img, (cx, cy), (x2, y2), (25, 18, 12), 2)
    cv2.circle(img, (cx, cy), r, (30, 22, 16), 4)
    cv2.circle(img, (cx, cy), int(0.2 * PPG), (95, 70, 48), -1)


def _add_pier(img: np.ndarray, x0_g: float, y0_g: float) -> None:
    """Draw a wooden pier with dark vertical plank gaps over blue water."""
    x0, y0 = int(x0_g * PPG), int(y0_g * PPG)
    cv2.rectangle(img, (x0 - PPG, y0 - 2 * PPG), (img.shape[1] - 1, y0 + 4 * PPG), (42, 68, 92), -1)
    for i in range(5):
        px = x0 + int(i * 1.15 * PPG)
        cv2.rectangle(img, (px, y0), (px + int(0.95 * PPG), y0 + int(1.8 * PPG)), (145, 92, 42), -1)
        cv2.rectangle(img, (px - int(0.18 * PPG), y0), (px, y0 + int(1.8 * PPG)), (18, 22, 26), -1)


def _portal_centres(portals: list[dict]) -> list[tuple[float, float]]:
    return [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for p in portals for a, b in [p["bounds"]]]


def _draw_closed_tower(
    *,
    vertical_divider_x: float | None = None,
    chord_divider_degs: tuple[float, float] | None = None,
) -> np.ndarray:
    img = _grass_bg(24, 20)
    cx, cy = 10 * PPG, 10 * PPG
    r_mid = 5 * PPG
    wall_w = int(0.6 * PPG)

    cv2.circle(img, (cx, cy), r_mid, (120, 82, 48), -1)
    cv2.circle(img, (cx, cy), r_mid, (52, 56, 62), wall_w)
    cv2.circle(img, (cx, cy), int(r_mid - wall_w / 2), (24, 26, 30), 2)
    cv2.circle(img, (cx, cy), int(r_mid + wall_w / 2), (24, 26, 30), 2)

    div_half = int(0.15 * PPG)
    if vertical_divider_x is not None:
        dx = int(round(vertical_divider_x * PPG))
        half_chord = int(math.sqrt(5.0**2 - (vertical_divider_x - 10.0) ** 2) * PPG)
        y_top, y_bot = cy - half_chord, cy + half_chord
        cv2.rectangle(img, (dx - div_half, y_top), (dx + div_half, y_bot), (52, 56, 62), -1)
        cv2.line(img, (dx - div_half, y_top), (dx - div_half, y_bot), (24, 26, 30), 2)
        cv2.line(img, (dx + div_half, y_top), (dx + div_half, y_bot), (24, 26, 30), 2)

    if chord_divider_degs is not None:
        p1, p2 = (
            (
                int(round(cx + r_mid * math.cos(math.radians(a)))),
                int(round(cy + r_mid * math.sin(math.radians(a)))),
            )
            for a in chord_divider_degs
        )
        cv2.line(img, p1, p2, (24, 26, 30), int(0.35 * PPG))
        cv2.line(img, p1, p2, (52, 56, 62), int(0.25 * PPG))

    return img


def _assert_ring_blocks_all_sight(walls: list[list[tuple[float, float]]]) -> None:
    angles = (*range(0, 360, 5), -1.0, -0.5, -0.25, -0.1, 0.0, 0.1, 0.25, 0.5, 1.0, 359.5)
    for deg in angles:
        rad = math.radians(deg)
        outside = (10.0 + 7.0 * math.cos(rad), 10.0 + 7.0 * math.sin(rad))
        assert ray_hits_walls(walls, (10.0, 10.0), outside), f"Sight leaked at {deg} deg"


def test_curved_tower_recovers_ring_divider_and_three_gap_portals():
    img = _draw_tower_with_divider_and_portals()
    draft = detect_draft(img, PPG)

    assert draft.auto_strategy == "paired-edges"
    assert draft.structural_walls

    # Expect all three portals: 2-grid bottom door, 1-grid top-right window, 1-grid divider door
    centres = _portal_centres(draft.portals)
    expected = [
        (10.0, 15.0),  # bottom double door
        (10.0 + 5.0 * math.cos(math.radians(-30)), 10.0 + 5.0 * math.sin(math.radians(-30))),
        (8.5, 12.5),  # divider doorway
    ]
    assert len(draft.portals) == 3, centres
    for target in expected:
        assert any(math.dist(c, target) <= 0.6 for c in centres), (target, centres)

    # Every wall point should lie near either the r=5 ring around (10,10) or the x=8.5 divider
    for wall in draft.structural_walls:
        for x, y in wall:
            on_ring = abs(math.hypot(x - 10.0, y - 10.0) - 5.0) <= 0.35
            on_div = abs(x - 8.5) <= 0.35 and 5.0 <= y <= 15.0
            assert on_ring or on_div, (x, y)


def test_spiral_stairs_and_pier_scenery_are_rejected():
    img = _draw_tower_with_divider_and_portals()
    _add_spiral_stairs(img, 12.2, 8.2, r_g=1.4)
    _add_pier(img, 16.5, 12.0)

    draft = detect_draft(img, PPG)

    # No wall points on the pier (x > 15.8) or inside the spiral staircase
    for wall in draft.structural_walls + draft.object_outlines:
        for x, y in wall:
            assert x <= 15.8, f"Pier/scenery leaked into wall at ({x}, {y})"
            assert math.hypot(x - 12.2, y - 8.2) > 1.0, f"Stairs leaked into wall at ({x}, {y})"

    # No extra portals on the pier or stairs
    for c in _portal_centres(draft.portals):
        assert c[0] <= 15.8, f"False portal on pier at {c}"
    assert len(draft.portals) == 3


def test_flat_concentric_rings_on_uniform_floor_do_not_trigger_curved_wall_band():
    """Two thin rings with identical interior and exterior floor colour are weak evidence."""
    img = _grass_bg(20, 20)
    cx, cy = 10 * PPG, 10 * PPG
    cv2.circle(img, (cx, cy), int(4.7 * PPG), (30, 30, 30), 2)
    cv2.circle(img, (cx, cy), int(5.3 * PPG), (30, 30, 30), 2)
    # Add a clear straight rectangular wall so paired-edges has real structure
    cv2.rectangle(img, (2 * PPG, 2 * PPG), (5 * PPG, 2 * PPG + 12), (30, 30, 30), -1)

    assert detect_curved_walls(img, PPG, []) is None
    draft = detect_draft(img, PPG)
    # Existing paired-edges still detects the straight wall at y~2.15
    assert any(
        abs(y - 2.15) <= 0.35 and 1.5 <= x <= 5.5 for w in draft.structural_walls for x, y in w
    )


def test_standalone_spiral_staircase_does_not_trigger_curved_wall_band():
    """A large spiral staircase with radial treads is rejected even if its rim is thick."""
    img = _grass_bg(20, 20)
    _add_spiral_stairs(img, 10.0, 10.0, r_g=2.5)
    cv2.circle(img, (10 * PPG, 10 * PPG), int(2.5 * PPG), (30, 22, 16), int(0.35 * PPG))

    assert detect_curved_walls(img, PPG, []) is None


@pytest.mark.parametrize(
    "tower_kwargs",
    [
        pytest.param({"vertical_divider_x": 8.5}, id="away-from-wrap"),
        pytest.param({"chord_divider_degs": (0.0, 120.0)}, id="at-wrap"),
        pytest.param({"chord_divider_degs": (0.2, 120.0)}, id="just-past-wrap"),
        pytest.param({"chord_divider_degs": (359.8, 120.0)}, id="just-before-wrap"),
    ],
)
def test_closed_ring_with_divider_closes_and_blocks_sight(tower_kwargs: dict):
    draft = detect_draft(_draw_closed_tower(**tower_kwargs), PPG)

    assert draft.auto_strategy == "paired-edges"
    assert draft.portals == []

    deg = node_degrees(draft.structural_walls)
    assert [pt for pt, count in deg.items() if count < 2] == []

    dividers = [w for w in draft.structural_walls if len(w) == 2]
    ring_walls = [w for w in draft.structural_walls if len(w) > 2]
    assert len(dividers) == 1
    ring_ends = {p for w in ring_walls for p in (w[0], w[-1])}
    assert {dividers[0][0], dividers[0][-1]} <= ring_ends

    _assert_ring_blocks_all_sight(draft.structural_walls)


def test_uninterrupted_closed_ring_without_divider_closes_and_blocks_sight():
    draft = detect_draft(_draw_closed_tower(), PPG)

    assert draft.auto_strategy == "paired-edges"
    assert draft.portals == []
    assert len(draft.structural_walls) == 1
    ring = draft.structural_walls[0]
    assert ring[0] == ring[-1]
    _assert_ring_blocks_all_sight(draft.structural_walls)


def test_ring_with_real_portal_gaps_retains_gaps_and_connected_portal_ends():
    draft = detect_draft(_draw_tower_with_divider_and_portals(), PPG)

    assert len(draft.portals) == 3
    open_ends = {p for w in draft.structural_walls if w[0] != w[-1] for p in (w[0], w[-1])}
    for portal in draft.portals:
        assert portal["wall_ends"] == [True, True], portal
        assert all(end in open_ends for end in portal["bounds"]), portal

    for open_deg in (90.0, -30.0):
        rad = math.radians(open_deg)
        outside = (10.0 + 7.0 * math.cos(rad), 10.0 + 7.0 * math.sin(rad))
        assert not ray_hits_walls(draft.structural_walls, (10.0, 10.0), outside), (
            f"Real portal gap at {open_deg} deg was wrongly closed"
        )
