import numpy as np
import pytest

from map_to_uvtt.detection import detect_draft
from map_to_uvtt.detection.painted_portals import fit_jambs


def _windows(center: int) -> np.ndarray:
    rgb = np.full((700, 1200, 3), 90, dtype=np.uint8)
    rgb[center - 20 : center + 20, 100:1100] = 5
    rgb[center - 18 : center + 18, 102:1098] = 180
    for x in (300, 700):
        rgb[center - 20 : center + 20, x : x + 100] = 90
        rgb[200:209, x : x + 100] = 5
        rgb[202:207, x + 2 : x + 98] = (135, 185, 215)
    return rgb


@pytest.mark.parametrize("inset", [0, 14])
def test_framed_windows_preserve_a_plain_wooden_door_across_a_masonry_gap(inset):
    rgb = _windows(200)
    rgb[480:520, 100:1100] = 5
    rgb[482:518, 102:1098] = 180
    rgb[480:520, 400:500] = 90
    rgb[490:510, 400 + inset : 500 - inset] = (150, 90, 40)

    draft = detect_draft(rgb, 100, "paired-edges")
    assert sorted(p["bounds"] for p in draft.portals) == [
        [(3, 2), (4, 2)],
        [(4, 5), (5, 5)],
        [(7, 2), (8, 2)],
    ]


def test_upper_face_glass_attaches_to_both_offset_masonry_ends():
    draft = detect_draft(_windows(220), 100, "paired-edges")
    assert len(draft.portals) == 2
    ends = {p for line in draft.structural_walls for p in (line[0], line[-1])}
    for portal in draft.portals:
        assert all(p in ends and 2.15 < p[1] < 2.25 for p in portal["bounds"])


def test_inner_wall_remnant_at_a_jamb_does_not_block_the_doorway():
    walls = [[(1, 3), (3.3, 3)], [(4, 3), (4.8, 3)], [(5.2, 3), (8, 3)]]
    fitted, _ = fit_jambs(walls, [((4, 3), (5, 3))])
    assert fitted == [[(1, 3), (4, 3)], [(5, 3), (8, 3)]]


def test_clearing_a_double_leaf_keeps_the_outer_support_at_an_adjacent_post():
    walls = [
        [(1, 3), (4.8, 3)],
        [(5.2, 3), (6, 3)],
        [(7, 2), (7, 2.8)],
        [(7.2, 3), (9, 3)],
    ]
    fitted, _ = fit_jambs(walls, [((4, 3), (6, 3))])
    assert [(1, 3), (4, 3)] in fitted
    assert [(6, 3), (9, 3)] in fitted
    assert [(5.2, 3), (6, 3)] not in fitted


def test_outlined_leaves_and_glass_interrupt_masonry_but_not_nearby_furniture():
    rgb = np.full((600, 1200, 3), 90, dtype=np.uint8)
    rgb[182:218, 100:1100] = 5
    rgb[184:216, 102:1098] = 180
    for x, colour in [(300, (95, 60, 35)), (700, (135, 185, 215))]:
        rgb[182:218, x : x + 100] = 90
        rgb[192:201, x : x + 100] = 5
        rgb[194:199, x + 2 : x + 98] = colour
    rgb[182:218, 500:600] = 90
    rgb[380:420, 100:1100] = 20
    rgb[382:418, 102:1098] = 130
    for x in (200, 400, 600, 800):
        rgb[390:410, x : x + 100] = (160, 90, 45)
    rgb[392:401, 700:800] = 5
    rgb[394:399, 702:798] = (95, 60, 35)
    # A projecting handle has no wall at its far end.
    rgb[380:420, 1000:1100] = 90
    rgb[300:, 1100:] = 160
    rgb[392:401, 1000:1100] = 5
    rgb[394:399, 1002:1098] = (95, 60, 35)

    draft = detect_draft(rgb, 100, "paired-edges")
    assert sorted(p["bounds"] for p in draft.portals) == [
        [(3, 2), (4, 2)],
        [(7, 2), (8, 2)],
    ]


def test_paired_leaves_span_one_portal_and_clear_the_entire_crossing():
    rgb = np.full((500, 1000, 3), 90, dtype=np.uint8)
    for y in (100, 300):
        rgb[y - 16 : y + 16, 100:900] = 5
        rgb[y - 14 : y + 14, 102:898] = 180
        rgb[y - 16 : y + 16, 400:600] = 90
        rgb[y - 16 : y + 16, 500:600] = 60
        for x, top in [(400, y - 8), (500, y)]:
            rgb[top : top + 8, x : x + 100] = 5
            rgb[top + 2 : top + 6, x + 2 : x + 98] = (90, 60, 40)
    draft = detect_draft(rgb.transpose(1, 0, 2), 100, "paired-edges")
    assert sorted(p["bounds"] for p in draft.portals) == [
        [(1, 4), (1, 6)],
        [(3, 4), (3, 6)],
    ]
    for wall in draft.structural_walls:
        for a, b in zip(wall, wall[1:], strict=False):
            assert max(a[1], b[1]) <= 4 or min(a[1], b[1]) >= 6


def test_perpendicular_door_jambs_meet_at_a_painted_corner_post():
    rgb = np.full((700, 900, 3), 90, dtype=np.uint8)
    for x, y, u, w in [(100, 284, 500, 316), (484, 300, 516, 600), (480, 280, 520, 320)]:
        rgb[y:w, x:u] = 5
        rgb[y + 2 : w - 2, x + 2 : u - 2] = 180
    for image, x, y in [(rgb, 300, 300), (rgb.transpose(1, 0, 2), 400, 500)]:
        image[y - 16 : y + 16, x : x + 100] = 90
        image[y - 8 : y, x : x + 100] = 5
        image[y - 6 : y - 2, x + 2 : x + 98] = (90, 60, 40)
    draft = detect_draft(rgb, 100, "paired-edges")
    segments = [
        set((a, b)) for line in draft.structural_walls for a, b in zip(line, line[1:], strict=False)
    ]
    assert {(4, 3), (5, 3)} in segments
    assert {(5, 3), (5, 4)} in segments
