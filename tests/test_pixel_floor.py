"""Regression tests for pixel-art fake-perspective floor-boundary detection."""

from collections.abc import Collection

import cv2
import numpy as np
import pytest

from enrich_uvtt.detection import detect_draft
from enrich_uvtt.detection.wall_detect import pixel_floor_walls

PPG = 40
VOID = (38, 28, 40)
TRIM = (56, 42, 54)
WALL_FACE = (220, 208, 182)
FLOOR_A = (96, 84, 120)
FLOOR_B = (60, 50, 80)
DECOR = (150, 140, 180)
WOOD = (156, 102, 58)


def _fill_floor_cell(rgb: np.ndarray, row: int, col: int, *, decorate: bool = False) -> None:
    y0, x0 = row * PPG, col * PPG
    patch = np.full((PPG, PPG, 3), FLOOR_A, dtype=np.uint8)
    patch[1::2, ::2] = FLOOR_B
    patch[::2, 1::2] = FLOOR_B
    if decorate:
        patch[4 : PPG - 4, 4 : PPG - 4] = DECOR
    rgb[y0 : y0 + PPG, x0 : x0 + PPG] = patch


def _fill_wall_face(rgb: np.ndarray, row: int, col: int) -> None:
    y0, x0 = row * PPG, col * PPG
    rgb[y0 : y0 + PPG, x0 : x0 + PPG] = WALL_FACE


def _pixel_dungeon(
    rows: int,
    cols: int,
    floor_cells: set[tuple[int, int]],
    *,
    decorated: Collection[tuple[int, int]] = (),
    upright_faces: bool = True,
    all_sides_wall: bool = False,
) -> np.ndarray:
    """Build a pixel-art battlemat with void border and optional painted wall faces."""
    rgb = np.full((rows * PPG, cols * PPG, 3), VOID, dtype=np.uint8)
    # Subtle pixel-art border trim, like real tilesets.
    rgb[0:2, :] = TRIM
    rgb[-2:, :] = TRIM
    for r, c in floor_cells:
        _fill_floor_cell(rgb, r, c, decorate=(r, c) in decorated)
        if upright_faces and r > 0 and (r - 1, c) not in floor_cells:
            _fill_wall_face(rgb, r - 1, c)
        if all_sides_wall:
            for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in floor_cells:
                    _fill_wall_face(rgb, nr, nc)
    return rgb


def _segments(
    walls: list[list[tuple[float, float]]],
) -> set[tuple[tuple[float, float], tuple[float, float]]]:
    out = set()
    for line in walls:
        for a, b in zip(line, line[1:], strict=False):
            p, q = (round(a[0], 3), round(a[1], 3)), (round(b[0], 3), round(b[1], 3))
            out.add((p, q) if p <= q else (q, p))
    return out


def test_fake_perspective_pixel_dungeon_reveals_upright_faces_and_inset():
    # Two 3x4 rooms connected by an open 1-cell passage at (4, 4), with painted north wall faces.
    left = {(r, c) for r in range(2, 6) for c in range(1, 4)}
    right = {(r, c) for r in range(2, 6) for c in range(5, 8)}
    floor = left | right | {(4, 4)}
    rgb = _pixel_dungeon(8, 9, floor, decorated={(3, 2), (3, 6)})

    draft = detect_draft(rgb, PPG)
    assert draft.auto_strategy == "floor-boundary"
    assert draft.strategy_used == "floor-boundary"
    assert draft.portals == []
    assert draft.object_outlines == []
    assert len(draft.structural_walls) == 1
    assert draft.structural_walls[0][0] == draft.structural_walls[0][-1]
    segs = _segments(draft.structural_walls)
    # Painted upright north wall faces (including the narrow corridor) sit at their far edge.
    assert ((0.9, 1.0), (4.1, 1.0)) in segs
    assert ((4.1, 3.0), (4.9, 3.0)) in segs
    assert ((4.9, 1.0), (8.1, 1.0)) in segs
    # Non-upright edges reveal 0.1 grid past the floor edge and survive cleanup snapping.
    assert ((0.9, 1.0), (0.9, 6.1)) in segs
    assert ((8.1, 1.0), (8.1, 6.1)) in segs
    assert ((0.9, 6.1), (4.1, 6.1)) in segs
    assert ((4.1, 5.1), (4.9, 5.1)) in segs
    assert ((4.9, 6.1), (8.1, 6.1)) in segs


def test_flat_pixel_dungeon_reveals_inset_after_cleanup_without_upright_expansion():
    # No painted upright wall faces: all four sides reveal 0.1 grid past the floor edge.
    floor = {(r, c) for r in range(2, 6) for c in range(2, 6)}
    rgb = _pixel_dungeon(8, 8, floor, upright_faces=False)

    draft = detect_draft(rgb, PPG)
    assert draft.strategy_used == "floor-boundary"
    assert draft.portals == []
    assert _segments(draft.structural_walls) == {
        ((1.9, 1.9), (6.1, 1.9)),
        ((6.1, 1.9), (6.1, 6.1)),
        ((1.9, 6.1), (6.1, 6.1)),
        ((1.9, 1.9), (1.9, 6.1)),
    }


def test_symmetric_four_sided_pixel_walls_are_not_treated_as_upright_north_faces():
    # Painted wall tiles on all four sides indicate flat top-down walls, not fake-3D north faces.
    floor = {(r, c) for r in range(2, 10) for c in range(2, 10)}
    rgb = _pixel_dungeon(12, 12, floor, upright_faces=False, all_sides_wall=True)

    draft = detect_draft(rgb, PPG)
    assert draft.strategy_used == "floor-boundary"
    assert _segments(draft.structural_walls) == {
        ((1.9, 1.9), (10.1, 1.9)),
        ((10.1, 1.9), (10.1, 10.1)),
        ((1.9, 10.1), (10.1, 10.1)),
        ((1.9, 1.9), (1.9, 10.1)),
    }


def test_background_dominant_pixel_dungeon_excludes_void_from_floor_palette():
    # Void occupies >75% of the image (#1 global colour); floor is a single 4x4 room.
    floor = {(r, c) for r in range(5, 9) for c in range(5, 9)}
    rgb = _pixel_dungeon(14, 14, floor)

    draft = detect_draft(rgb, PPG)
    assert draft.strategy_used == "floor-boundary"
    assert draft.portals == []
    assert _segments(draft.structural_walls) == {
        ((4.9, 4.0), (9.1, 4.0)),
        ((9.1, 4.0), (9.1, 9.1)),
        ((4.9, 9.1), (9.1, 9.1)),
        ((4.9, 4.0), (4.9, 9.1)),
    }


def test_pixel_dungeon_keeps_real_wooden_door_while_ignoring_open_passage():
    left = {(r, c) for r in range(2, 6) for c in range(1, 4)}
    right = {(r, c) for r in range(2, 6) for c in range(5, 8)}
    floor = left | right | {(4, 4)}
    rgb = _pixel_dungeon(8, 9, floor, upright_faces=False)
    # Draw a horizontal brown wooden door across the top wall of the left room at x=2..3, y=2.
    rgb[2 * PPG - 5 : 2 * PPG + 5, 2 * PPG : 3 * PPG] = WOOD

    draft = detect_draft(rgb, PPG)
    assert draft.strategy_used == "floor-boundary"
    assert len(draft.portals) == 1
    (portal,) = draft.portals
    assert portal["freestanding"] is False
    a, b = portal["bounds"]
    assert abs(a[1] - 1.9) < 0.05 and abs(b[1] - 1.9) < 0.05
    assert abs((a[0] + b[0]) / 2 - 2.5) < 0.15


def test_upright_thin_partition_stays_divided_and_hosts_wooden_door():
    # Two rooms separated by a 1-cell painted upright north wall at row 5 with a wooden door.
    upper = {(r, c) for r in range(2, 5) for c in range(1, 6)}
    lower = {(r, c) for r in range(6, 9) for c in range(1, 6)}
    rgb = _pixel_dungeon(10, 7, upper | lower)
    # Door bar near the far edge of the upright partition at row 5, col 3.
    rgb[5 * PPG + 4 : 5 * PPG + 12, 3 * PPG : 4 * PPG] = WOOD

    draft = detect_draft(rgb, PPG)
    assert draft.strategy_used == "floor-boundary"
    assert len(draft.portals) == 1
    (portal,) = draft.portals
    assert portal["freestanding"] is False
    a, b = portal["bounds"]
    assert abs(a[1] - 5.0) < 0.05 and abs(b[1] - 5.0) < 0.05
    assert abs((a[0] + b[0]) / 2 - 3.5) < 0.15
    segs = _segments(draft.structural_walls)
    assert any(
        abs(p[1] - 5.0) < 0.01 and abs(q[1] - 5.0) < 0.01 and p[0] < 1.0 and q[0] > 2.9
        for p, q in segs
    )
    assert any(
        abs(p[1] - 5.0) < 0.01 and abs(q[1] - 5.0) < 0.01 and p[0] < 4.1 and q[0] > 6.0
        for p, q in segs
    )


@pytest.mark.parametrize(("scale", "grid"), [(16, False), (128, True), (140, False)])
def test_upright_door_opens_through_its_jambs_beside_an_open_passage(scale, grid):
    floor = {(r, c) for r in range(2, 10) for c in range(1, 10) if r != 5 or c == 7}
    rgb = _pixel_dungeon(11, 11, floor)
    panel = rgb[5 * PPG : 6 * PPG, 3 * PPG : 4 * PPG]
    panel[6:-2, 8:-8] = WOOD
    panel[17:20, 8:-8] = panel[30:33, 8:-8] = TRIM
    rgb = cv2.resize(rgb, (11 * scale, 11 * scale), interpolation=cv2.INTER_NEAREST)
    if grid:
        rgb[::scale] = rgb[:, ::scale] = VOID

    draft = detect_draft(rgb, scale)
    (door,) = draft.portals
    (x0, y0), (x1, y1) = door["bounds"]
    assert door["closed"] and 3 <= x0 < 3.5 < x1 <= 4
    assert y0 == y1 and 5.25 < y0 < 6
    segments = _segments(draft.structural_walls)
    assert all(any(end in line for line in draft.structural_walls) for end in door["bounds"])
    for x in (3.5, 7.5):
        assert not any(a[0] < x < b[0] and 4 < a[1] < 7 for a, b in segments)


@pytest.mark.parametrize(("inset", "vertical"), [(2, False), (1, False), (1, True)])
def test_wooden_furniture_inside_floor_is_not_a_door_across_the_floor_boundary(inset, vertical):
    floor = {(r, c) for r in range(2, 7) for c in range(1, 7)}
    rgb = _pixel_dungeon(9, 8, floor, upright_faces=False)
    edge = 7 * PPG - inset
    furniture = rgb.swapaxes(0, 1) if vertical else rgb
    furniture[edge - 7 : edge, 2 * PPG + 8 : 3 * PPG - 8] = WOOD
    rgb[7 * PPG - 4 : 7 * PPG + 4, 4 * PPG : 5 * PPG] = WOOD

    draft = detect_draft(rgb, PPG)
    (door,) = draft.portals
    assert door["position"] == pytest.approx((4.5, 7.1), abs=0.05)


def test_separate_wooden_posts_flanking_solid_masonry_are_not_a_door():
    floor = {(r, c) for r in range(2, 10) for c in range(1, 10) if r != 5}
    rgb = _pixel_dungeon(11, 11, floor)
    panel = rgb[5 * PPG : 6 * PPG, 3 * PPG : 4 * PPG]
    panel[6:-2, 4:12] = panel[6:-2, 28:36] = WOOD

    draft = detect_draft(rgb, PPG)
    assert not draft.portals
    assert ((0.9, 5.0), (10.1, 5.0)) in _segments(draft.structural_walls)


def test_uninterrupted_timber_partition_is_not_a_row_of_doors():
    floor = {(r, c) for r in range(2, 10) for c in range(1, 10) if r != 5}
    rgb = _pixel_dungeon(11, 11, floor)
    rgb[5 * PPG : 6 * PPG, PPG : 10 * PPG] = WOOD

    draft = detect_draft(rgb, PPG)
    assert not draft.portals
    assert ((0.9, 5.0), (10.1, 5.0)) in _segments(draft.structural_walls)


def test_manual_paired_edges_stays_distinct_on_pixel_dungeon():
    floor = {(r, c) for r in range(2, 6) for c in range(1, 8)}
    rgb = _pixel_dungeon(8, 9, floor)

    auto = detect_draft(rgb, PPG, strategy="floor-boundary")
    manual = detect_draft(rgb, PPG, strategy="paired-edges")
    assert auto.auto_strategy == "floor-boundary"
    assert auto.strategy_used == "floor-boundary"
    assert manual.auto_strategy == "floor-boundary"
    assert manual.strategy_used == "paired-edges"
    assert _segments(auto.structural_walls) != _segments(manual.structural_walls)


def test_pixel_floor_falls_back_for_flat_or_smooth_images():
    flat = np.full((8 * PPG, 8 * PPG, 3), VOID, dtype=np.uint8)
    flat[2 * PPG : 6 * PPG, 2 * PPG : 6 * PPG] = FLOOR_A
    assert pixel_floor_walls(flat, PPG) is None

    # Smooth gradient exceeds the discrete pixel-art palette cap.
    ramp = np.linspace(0, 255, 8 * PPG, dtype=np.uint8)
    smooth = np.stack(
        [
            np.broadcast_to(ramp, (8 * PPG, 8 * PPG)),
            np.broadcast_to(ramp[:, None], (8 * PPG, 8 * PPG)),
            np.full((8 * PPG, 8 * PPG), 80, dtype=np.uint8),
        ],
        axis=-1,
    )
    assert pixel_floor_walls(smooth, PPG) is None
