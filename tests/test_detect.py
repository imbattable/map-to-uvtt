import io
import math

import cv2
import numpy as np
import pytest
from api_client import client, png, post_detect, post_export, post_redetect
from PIL import Image, ImageDraw
from wall_geometry import node_degrees, ray_hits_walls

from map_to_uvtt.detection import detect_draft

PPG = 40


def test_detector_handles_a_battlemat_smaller_than_one_grid_square():
    rgb = np.asarray(Image.new("RGB", (200, 200), "tan"))
    assert detect_draft(rgb, 400).editor_walls == []


@pytest.mark.parametrize("transpose", [False, True])
def test_off_grid_dark_walls_with_framed_inserts(transpose):
    image = Image.new("RGB", (440, 400), (128, 143, 90))
    draw = ImageDraw.Draw(image)
    draw.rectangle((98, 62, 387, 301), fill=(76, 65, 72), outline=(22, 22, 28), width=10)
    draw.rectangle((58, 102, 107, 261), outline=(22, 22, 28), width=10)
    for x, width in [(125, 28), (218, 50), (326, 28)]:
        draw.rectangle((x, 295, x + width - 1, 298), fill=(151, 106, 126))
    # A reflection along one edge of the top wall is not a framed portal.
    draw.rectangle((160, 62, 185, 68), fill=(151, 106, 126))
    rgb = np.asarray(image)
    draft = detect_draft(rgb.transpose(1, 0, 2) if transpose else rgb, PPG, "paired-edges")
    assert len(draft.portals) == 3
    assert all(not p["freestanding"] for p in draft.portals)
    ends = {end for portal in draft.portals for end in portal["bounds"]}
    assert ends <= {p for wall in draft.structural_walls for p in (wall[0], wall[-1])}
    points = {(y, x) if transpose else (x, y) for wall in draft.structural_walls for x, y in wall}
    for x, y in [(63, 107), (63, 257), (103, 67), (383, 67), (383, 297)]:
        assert min(math.dist((x / PPG, y / PPG), point) for point in points) < 0.1


def test_dark_frame_does_not_hide_a_lighter_partition():
    image = Image.new("RGB", (400, 400), "tan")
    draw = ImageDraw.Draw(image)
    draw.rectangle((75, 75, 324, 324), outline=(22, 22, 28), width=10)
    draw.rectangle((196, 85, 203, 314), fill=(75, 75, 75))
    for x in (115, 240):
        draw.rectangle((x, 318, x + 39, 321), fill=(151, 106, 126))
    draft = detect_draft(np.asarray(image), PPG, "paired-edges")
    assert any(
        abs(x - 5) < 0.15 and abs(u - 5) < 0.15 and min(y, v) < 5 < max(y, v)
        for wall in draft.structural_walls
        for (x, y), (u, v) in zip(wall, wall[1:], strict=False)
    )


def void_room() -> bytes:
    """10x10 grid squares: uniform dark void with a light floor room from (2,2) to (8,8)."""
    image = Image.new("RGB", (400, 400), (25, 25, 30))
    ImageDraw.Draw(image).rectangle((80, 80, 320, 320), fill=(200, 180, 140))
    return png(image)


def walled_room() -> bytes:
    """Floor runs to the image edge; the room is bounded by thick dark walls (0.25 grid)."""
    image = Image.new("RGB", (400, 400), (200, 180, 140))
    draw = ImageDraw.Draw(image)
    for x in range(400):
        draw.line((x, 0, x, 400), fill=(170 + x // 12, 150 + x // 15, 110))
    draw.rectangle((80, 80, 320, 320), outline=(40, 30, 30), width=10)
    return png(image)


def open_and_detect(data: bytes, **extra: str) -> dict:
    resp = post_detect(data, PPG, **extra)
    assert resp.status_code == 200, resp.text
    return resp.json()


def corners(walls: list[dict]) -> set[tuple[float, float]]:
    return {(round(x), round(y)) for w in walls for x, y in w["points"]}


def test_void_border_picks_floor_boundary():
    result = open_and_detect(void_room())
    assert result["auto_strategy"] == "floor-boundary"
    assert result["strategy_used"] == "floor-boundary"
    assert {(2, 2), (8, 2), (8, 8), (2, 8)} <= corners(result["structural_walls"])
    assert result["object_outlines"] == []
    assert all(w["source"] == "detector" for w in result["structural_walls"])


def assert_closed(walls: list[dict]) -> None:
    """Every wall end meets another wall end, or the wall closes on itself."""
    ends = [
        tuple(w["points"][i]) for w in walls for i in (0, -1) if w["points"][0] != w["points"][-1]
    ]
    for end in ends:
        assert ends.count(end) >= 2, end


def test_floor_boundary_walls_hug_the_room_outside_and_stay_closed():
    walls = open_and_detect(void_room())["structural_walls"]
    for wall in walls:
        for x, y in wall["points"]:
            assert 1.85 - 1e-6 <= x <= 8.15 + 1e-6 and 1.85 - 1e-6 <= y <= 8.15 + 1e-6, (x, y)
            assert not (2 + 1e-6 < x < 8 - 1e-6 and 2 + 1e-6 < y < 8 - 1e-6)
            assert min(abs(x - 2), abs(x - 8), abs(y - 2), abs(y - 8)) <= 0.15 + 1e-6, (x, y)
    # Normal floor outlines actually reveal ~0.1 grid past the floor edge (not 0.05 or 0).
    xs = [x for w in walls for x, _ in w["points"]]
    ys = [y for w in walls for _, y in w["points"]]
    assert min(xs) <= 1.93 and max(xs) >= 8.07
    assert min(ys) <= 1.95 and max(ys) >= 8.05
    assert_closed(walls)


@pytest.mark.parametrize("width_px", [2, 4])
def test_floor_boundary_preserves_thin_partitions_at_centre_while_keeping_outer_inset(width_px):
    from map_to_uvtt.detection.wall_cleanup import clean_walls
    from map_to_uvtt.detection.wall_detect import floor_crossing, floor_mask_walls

    work_ppg = 24
    floor = np.zeros((10 * work_ppg, 10 * work_ppg), np.uint8)
    x0 = 5 * work_ppg - width_px // 2
    x1 = x0 + width_px
    floor[2 * work_ppg : 8 * work_ppg, 2 * work_ppg : x0] = 1
    floor[2 * work_ppg : 8 * work_ppg, x1 : 8 * work_ppg] = 1

    segs = floor_mask_walls(floor, work_ppg)
    walls, outlines = clean_walls(segs, 10.0, 10.0, floor_crossing(floor, work_ppg))
    assert outlines == []
    # Partition narrower than 2 * INSET is preserved at its centreline and meets both outer walls.
    assert any(
        abs(a[0] - 5.0) <= 0.03
        and abs(b[0] - 5.0) <= 0.03
        and min(a[1], b[1]) <= 1.95
        and max(a[1], b[1]) >= 8.05
        for wall in walls
        for a, b in zip(wall, wall[1:], strict=False)
    )
    # Normal exterior walls keep the full 0.1 reveal.
    xs = [x for w in walls for x, _ in w]
    ys = [y for w in walls for _, y in w]
    assert min(xs) == pytest.approx(1.9, abs=0.02)
    assert max(xs) == pytest.approx(8.1, abs=0.02)
    assert min(ys) == pytest.approx(1.9, abs=0.02)
    assert max(ys) == pytest.approx(8.1, abs=0.02)


@pytest.mark.parametrize("width_px", [3, 4])
def test_floor_boundary_preserves_thin_rgb_partitions_through_detect_draft(width_px):
    work_ppg = 24
    rgb = np.full((10 * work_ppg, 10 * work_ppg, 3), (20, 22, 26), dtype=np.uint8)
    x0 = 5 * work_ppg - width_px // 2
    x1 = x0 + width_px
    rgb[2 * work_ppg : 8 * work_ppg, 2 * work_ppg : x0] = (205, 190, 155)
    rgb[2 * work_ppg : 8 * work_ppg, x1 : 8 * work_ppg] = (205, 190, 155)

    draft = detect_draft(rgb, work_ppg, "floor-boundary")
    walls = draft.structural_walls
    assert draft.object_outlines == []
    assert any(
        abs(a[0] - 5.0) <= 0.03
        and abs(b[0] - 5.0) <= 0.03
        and min(a[1], b[1]) <= 1.97
        and max(a[1], b[1]) >= 8.03
        for wall in walls
        for a, b in zip(wall, wall[1:], strict=False)
    )
    xs = [x for w in walls for x, _ in w]
    ys = [y for w in walls for _, y in w]
    assert min(xs) == pytest.approx(1.9, abs=0.07)
    assert max(xs) == pytest.approx(8.1, abs=0.07)
    assert min(ys) == pytest.approx(1.9, abs=0.07)
    assert max(ys) == pytest.approx(8.1, abs=0.07)


def _divided_void_room(orientation: str, *, doorway: bool = False) -> np.ndarray:
    ppg = 70
    rgb = np.full((10 * ppg, 10 * ppg, 3), (25, 25, 30), dtype=np.uint8)
    rgb[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (200, 180, 140)
    rgb[2 * ppg : 8 * ppg, 5 * ppg - 5 : 5 * ppg + 5] = (25, 25, 30)
    if doorway:
        rgb[int(4.5 * ppg) : int(5.5 * ppg), 5 * ppg - 5 : 5 * ppg + 5] = (200, 180, 140)
    return rgb if orientation == "vertical" else np.swapaxes(rgb, 0, 1).copy()


def _orient_pt(orientation: str, across: float, along: float) -> tuple[float, float]:
    return (across, along) if orientation == "vertical" else (along, across)


def _assert_outer_reveal(walls: list[list[tuple[float, float]]]) -> None:
    xs = [x for w in walls for x, _ in w]
    ys = [y for w in walls for _, y in w]
    assert min(xs) == pytest.approx(1.9, abs=0.07)
    assert max(xs) == pytest.approx(8.1, abs=0.07)
    assert min(ys) == pytest.approx(1.9, abs=0.07)
    assert max(ys) == pytest.approx(8.1, abs=0.07)


@pytest.mark.parametrize("orientation", ["vertical", "horizontal"])
def test_floor_boundary_preserves_10px_divider_at_70ppg_end_to_end(orientation: str):
    draft = detect_draft(_divided_void_room(orientation), 70.0)
    assert draft.auto_strategy == "floor-boundary"
    assert draft.strategy_used == "floor-boundary"
    assert draft.object_outlines == []

    walls = draft.structural_walls
    assert ray_hits_walls(
        walls, _orient_pt(orientation, 3.5, 5.0), _orient_pt(orientation, 6.5, 5.0)
    )

    axis = 0 if orientation == "vertical" else 1
    other = 1 - axis
    divider_segs = [
        (a, b)
        for w in walls
        for a, b in zip(w, w[1:], strict=False)
        if abs(a[axis] - 5.0) <= 0.3 and abs(b[axis] - 5.0) <= 0.3
    ]
    assert divider_segs
    assert all(abs(p[axis] - 5.0) <= 0.05 for seg in divider_segs for p in seg)
    assert min(p[other] for seg in divider_segs for p in seg) <= 1.97
    assert max(p[other] for seg in divider_segs for p in seg) >= 8.03
    assert sum(math.dist(a, b) for a, b in divider_segs) == pytest.approx(6.2, abs=0.25)

    ends = [w[i] for w in walls for i in (0, -1) if w[0] != w[-1]]
    for end in {p for seg in divider_segs for p in seg}:
        assert ends.count(end) >= 2, end
    _assert_outer_reveal(walls)


@pytest.mark.parametrize("orientation", ["vertical", "horizontal"])
def test_floor_boundary_keeps_doorway_clear_in_10px_divider_at_70ppg(orientation: str):
    draft = detect_draft(_divided_void_room(orientation, doorway=True), 70.0)
    walls = draft.structural_walls

    assert not ray_hits_walls(
        walls, _orient_pt(orientation, 3.5, 5.0), _orient_pt(orientation, 6.5, 5.0)
    )
    for along in (3.2, 6.8):
        assert ray_hits_walls(
            walls, _orient_pt(orientation, 3.5, along), _orient_pt(orientation, 6.5, along)
        )

    axis = 0 if orientation == "vertical" else 1
    other = 1 - axis
    divider_segs = [
        (a, b)
        for w in walls
        for a, b in zip(w, w[1:], strict=False)
        if abs(a[axis] - 5.0) <= 0.3 and abs(b[axis] - 5.0) <= 0.3
    ]
    assert 4.4 <= sum(math.dist(a, b) for a, b in divider_segs) <= 5.6

    ends = [w[i] for w in walls for i in (0, -1) if w[0] != w[-1]]
    outer_wing_ends = [p for seg in divider_segs for p in seg if p[other] <= 2.0 or p[other] >= 8.0]
    assert len(outer_wing_ends) == 2
    for end in outer_wing_ends:
        assert ends.count(end) >= 2, end
    _assert_outer_reveal(walls)


def test_floor_boundary_preserves_middle_wall_and_portals_between_two_doors_at_70ppg():
    ppg = 70
    rgb = np.full((10 * ppg, 10 * ppg, 3), (25, 25, 30), dtype=np.uint8)
    rgb[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (200, 180, 140)
    rgb[2 * ppg : 8 * ppg, 5 * ppg - 5 : 5 * ppg + 5] = (25, 25, 30)
    for y0, y1 in ((3, 4), (6, 7)):
        rgb[y0 * ppg : y1 * ppg, 5 * ppg - 5 : 5 * ppg + 5] = (200, 180, 140)

    draft = detect_draft(rgb, float(ppg))
    walls = draft.structural_walls
    for y in (2.5, 5.0, 7.5):
        assert ray_hits_walls(walls, (3.5, y), (6.5, y))
    for y in (3.5, 6.5):
        assert not ray_hits_walls(walls, (3.5, y), (6.5, y))

    centres = sorted(
        ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for p in draft.portals for a, b in [p["bounds"]]
    )
    assert len(centres) == 2
    assert centres[0][0] == pytest.approx(5.0, abs=0.1)
    assert centres[0][1] == pytest.approx(3.5, abs=0.2)
    assert centres[1][0] == pytest.approx(5.0, abs=0.1)
    assert centres[1][1] == pytest.approx(6.5, abs=0.2)


@pytest.mark.parametrize("staggered_doorways", [False, True])
def test_floor_boundary_preserves_three_unit_spaced_vertical_partitions_at_70ppg(
    staggered_doorways: bool,
):
    ppg = 70
    rgb = np.full((10 * ppg, 10 * ppg, 3), (25, 25, 30), dtype=np.uint8)
    rgb[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (200, 180, 140)
    for x in (4, 5, 6):
        rgb[2 * ppg : 8 * ppg, x * ppg - 5 : x * ppg + 5] = (25, 25, 30)
    doors = {4: (3.0, 4.0), 5: (4.5, 5.5), 6: (6.0, 7.0)} if staggered_doorways else {}
    for x, (y0, y1) in doors.items():
        rgb[int(y0 * ppg) : int(y1 * ppg), x * ppg - 5 : x * ppg + 5] = (200, 180, 140)

    draft = detect_draft(rgb, float(ppg))
    walls = draft.structural_walls
    for x in (4, 5, 6):
        if x in doors:
            y0, y1 = doors[x]
            assert not ray_hits_walls(walls, (x - 0.5, (y0 + y1) / 2), (x + 0.5, (y0 + y1) / 2))
            for y in (2.5, 7.5):
                assert ray_hits_walls(walls, (x - 0.5, y), (x + 0.5, y))
        else:
            assert ray_hits_walls(walls, (x - 0.5, 5.0), (x + 0.5, 5.0))


def test_manual_floor_boundary_skips_void_recovery_on_non_uniform_border():
    ppg = 70
    rgb = np.full((10 * ppg, 10 * ppg, 3), (30, 30, 30), dtype=np.uint8)
    rgb[::4, :] = (20, 20, 20)
    rgb[1::4, :] = (40, 40, 40)
    rgb[2::4, :] = (160, 160, 160)
    rgb[3::4, :] = (180, 180, 180)
    rgb[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (230, 210, 170)
    rgb[2 * ppg : 8 * ppg, 5 * ppg - 5 : 5 * ppg + 5] = (100, 100, 100)

    draft = detect_draft(rgb, float(ppg), strategy="floor-boundary")
    assert draft.auto_strategy == "paired-edges"
    assert not ray_hits_walls(draft.structural_walls, (3.5, 5.0), (6.5, 5.0))


@pytest.mark.parametrize("textured", [False, True])
def test_room_trim_does_not_become_a_connector(textured):
    rgb = np.full((700, 700, 3), 25, dtype=np.uint8)
    if textured:
        for row, grey in enumerate([20, 40, 160, 180]):
            rgb[row::4, :] = grey
    rgb[140:560, 140:560] = (210, 175, 130)
    rgb[147:161, 280:340] = (150, 90, 40)

    draft = detect_draft(rgb, 70, strategy="floor-boundary" if textured else None)
    assert draft.auto_strategy == ("paired-edges" if textured else "floor-boundary")
    assert draft.portals == []
    assert ray_hits_walls(draft.structural_walls, (4.5, 1.5), (4.5, 2.5))


def test_floor_boundary_shifted_divider_room_keeps_whole_perimeter_closed():
    ppg = 70
    rgb = np.full((10 * ppg, 10 * ppg, 3), (25, 25, 30), dtype=np.uint8)
    rgb[2 * ppg + 4 : 8 * ppg + 4, 2 * ppg : 8 * ppg] = (200, 180, 140)
    rgb[2 * ppg + 4 : 8 * ppg + 4, 5 * ppg - 5 : 5 * ppg + 5] = (25, 25, 30)

    draft = detect_draft(rgb, float(ppg))
    walls = draft.structural_walls
    assert ray_hits_walls(walls, (3.5, 5.0), (6.5, 5.0))
    open_ends = [p for p, d in node_degrees(walls).items() if d == 1]
    assert open_ends == []


def test_floor_boundary_rejects_printed_void_grid_lines_at_30ppg():
    ppg = 30
    rgb = np.full((10 * ppg, 10 * ppg, 3), (25, 25, 30), dtype=np.uint8)
    rgb[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (200, 180, 140)
    for g in range(3, 8):
        pos = g * ppg
        rgb[2 * ppg : 8 * ppg, pos - 1 : pos + 2] = (25, 25, 30)
        rgb[pos - 1 : pos + 2, 2 * ppg : 8 * ppg] = (25, 25, 30)

    draft = detect_draft(rgb, float(ppg))
    walls = draft.structural_walls
    assert len(walls) == 1
    assert walls[0][0] == walls[0][-1]
    assert not ray_hits_walls(walls, (3.5, 5.5), (6.5, 5.5))
    assert not ray_hits_walls(walls, (5.5, 3.5), (5.5, 6.5))


@pytest.mark.parametrize("transpose", [False, True])
def test_floor_boundary_rejects_phase_shifted_printed_void_grid_lines_at_30ppg(transpose: bool):
    ppg = 30
    rgb = np.full((10 * ppg, 10 * ppg, 3), (25, 25, 30), dtype=np.uint8)
    rgb[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (200, 180, 140)
    for g in range(3, 8):
        pos = g * ppg
        rgb[2 * ppg : 8 * ppg, pos + 1 : pos + 4] = (25, 25, 30)
        rgb[pos - 1 : pos + 2, 2 * ppg : 8 * ppg] = (25, 25, 30)
    if transpose:
        rgb = np.ascontiguousarray(rgb.transpose(1, 0, 2))

    draft = detect_draft(rgb, float(ppg))
    walls = draft.structural_walls
    assert len(walls) == 1
    assert walls[0][0] == walls[0][-1]
    assert not ray_hits_walls(walls, (3.5, 5.5), (6.5, 5.5))
    assert not ray_hits_walls(walls, (5.5, 3.5), (5.5, 6.5))


def test_floor_boundary_connects_t_branch_into_thin_divider_without_doubling():
    ppg = 70
    rgb = np.full((10 * ppg, 10 * ppg, 3), (25, 25, 30), dtype=np.uint8)
    rgb[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (200, 180, 140)
    rgb[2 * ppg : 8 * ppg, 5 * ppg - 5 : 5 * ppg + 5] = (25, 25, 30)
    rgb[5 * ppg - 5 : 5 * ppg + 5, 2 * ppg : 5 * ppg] = (25, 25, 30)

    draft = detect_draft(rgb, float(ppg))
    walls = draft.structural_walls
    deg = node_degrees(walls)
    assert [p for p, d in deg.items() if d == 1] == []

    # Sight rays across both dividers, including right next to the T-junction.
    assert ray_hits_walls(walls, (3.5, 3.5), (6.5, 3.5))
    assert ray_hits_walls(walls, (3.5, 6.5), (6.5, 6.5))
    assert ray_hits_walls(walls, (3.5, 3.5), (3.5, 6.5))
    assert ray_hits_walls(walls, (4.99, 4.7), (4.99, 5.3))

    # Connected T at (5, 5) with degree 3.
    t_nodes = [p for p, d in deg.items() if d >= 3 and math.dist(p, (5.0, 5.0)) <= 0.1]
    assert len(t_nodes) == 1

    # No doubled segments along the horizontal branch.
    branch_segs = [
        (a, b)
        for w in walls
        for a, b in zip(w, w[1:], strict=False)
        if abs(a[1] - 5.0) <= 0.15 and abs(b[1] - 5.0) <= 0.15
    ]
    assert sum(math.dist(a, b) for a, b in branch_segs) == pytest.approx(3.1, abs=0.2)


def test_shadow_on_a_straight_room_face_does_not_dent_or_break_the_wall():
    image = Image.new("RGB", (520, 400), (25, 25, 30))
    draw = ImageDraw.Draw(image)
    draw.rectangle((85, 92, 435, 320), fill=(200, 180, 140))
    draw.polygon([(180, 92), (193, 102), (204, 92)], fill=(75, 65, 55))
    draft = detect_draft(np.asarray(image), PPG)
    (room,) = draft.structural_walls
    assert room[0] == room[-1]
    top = [y for x, y in room if y < 3]
    assert max(top) - min(top) <= 0.05
    assert max(top) == pytest.approx(92 / PPG - 0.1, abs=0.05)


def test_detached_room_number_does_not_pull_wall_into_room():
    rgb = np.full((480, 480, 3), 255, dtype=np.uint8)
    cv2.rectangle(rgb, (80, 80), (400, 400), (20, 20, 20), 6)
    for y in (160, 240, 320):
        cv2.putText(rgb, "7", (91, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 4)
    draft = detect_draft(rgb, PPG)
    assert not ray_hits_walls(draft.structural_walls, (2.5, 3), (2.5, 9))
    assert ray_hits_walls(draft.structural_walls, (1, 6), (3, 6))


def test_printed_dashes_that_form_a_divider_are_not_numbers():
    rgb = np.full((480, 480, 3), 255, np.uint8)
    cv2.rectangle(rgb, (80, 80), (400, 400), (20, 20, 20), 6)
    for y in range(110, 370, 22):
        rgb[y : y + 20, 235:245] = 20
    assert ray_hits_walls(detect_draft(rgb, PPG).structural_walls, (5, 6), (7, 6))


def test_sustained_shallow_recess_is_not_a_shadow():
    rgb = np.full((480, 480, 3), 25, np.uint8)
    rgb[80:400, 80:400] = 200
    rgb[80:92, 160:320] = 25
    walls = detect_draft(rgb, PPG).structural_walls
    assert ray_hits_walls(walls, (6, 2.08), (6, 2.3))
    assert not ray_hits_walls(walls, (3, 2.08), (3, 2.3))


def test_stepped_partition_keeps_contact_at_both_outer_faces():
    rgb = np.full((480, 480, 3), 25, np.uint8)
    rgb[80:400, 80:400] = 200
    rgb[220:231, 80:240] = 25
    rgb[230:241, 240:400] = 25
    walls = detect_draft(rgb, PPG).structural_walls
    for x in (2.05, 9.95):
        assert ray_hits_walls(walls, (x, 5), (x, 6.5))


def test_shadow_cleanup_preserves_a_real_recess_and_a_chamfer():
    image = Image.new("RGB", (520, 400), (25, 25, 30))
    draw = ImageDraw.Draw(image)
    draw.polygon(
        [
            (80, 80),
            (400, 80),
            (440, 120),
            (440, 320),
            (280, 320),
            (280, 288),
            (220, 288),
            (220, 320),
            (80, 320),
        ],
        fill=(200, 180, 140),
    )
    draw.polygon([(180, 80), (193, 90), (204, 80)], fill=(75, 65, 55))
    walls = detect_draft(np.asarray(image), PPG).structural_walls
    assert ray_hits_walls(walls, (6.25, 7), (6.25, 7.6))
    assert ray_hits_walls(walls, (10.5, 2.1), (10.5, 2.85))


def test_low_saturation_wood_still_spans_a_narrow_connector():
    rgb = np.full((400, 400, 3), 25, dtype=np.uint8)
    floor = (200, 165, 135)
    rgb[40:160, 80:280] = floor
    rgb[240:360, 80:280] = floor
    rgb[160:240, 160:200] = floor
    rgb[176:184, 164:196] = (150, 105, 90)

    draft = detect_draft(rgb, PPG)
    (door,) = draft.portals
    assert door["position"] == pytest.approx((4.5, 4.5), abs=0.05)
    assert door["bounds"][0][0] < 4 and door["bounds"][1][0] > 5
    assert not ray_hits_walls(draft.structural_walls, (4.5, 4), (4.5, 5))


@pytest.mark.parametrize("width", [40, 46])
def test_two_doors_in_a_shadowed_neck_keep_square_approaches(width):
    rgb = np.full((480, 480, 3), 25, dtype=np.uint8)
    rgb[40:200, 40:440] = rgb[280:440, 40:440] = (200, 165, 135)
    rgb[200:280, 200 : 200 + width] = (200, 165, 135)
    mid = 200 + width // 2
    for y in (220, 260):
        rgb[y - 6 : y + 6, 200 : 200 + width] = (55, 45, 35)
        rgb[y - 4 : y + 4, mid - 16 : mid + 16] = (150, 105, 90)
    draft = detect_draft(rgb, PPG)
    assert len(draft.portals) == 2
    for door in draft.portals:
        left, right = door["bounds"]
        assert left[0] < 5 and right[0] > 6
        assert right[0] - left[0] == pytest.approx(width / PPG, abs=0.05)
        assert abs(left[1] - right[1]) <= 0.05
    assert not ray_hits_walls(draft.structural_walls, (5.5, 4), (5.5, 8))
    assert not ray_hits_walls(draft.structural_walls, (5.02, 4), (5.02, 8))


def shadowed_passage():
    rgb = np.full((700, 700, 3), 35, np.uint8)
    rgb[70:280, 70:630] = rgb[420:630, 70:630] = 150
    rgb[280:420, 312:388] = 150
    # The side walls cast longer shadows at the corners of the crosswall.
    x = np.abs(np.arange(70) - 35)
    y = np.abs(np.arange(60)[:, None] - 30)
    rgb[320:380, 315:385] = np.clip(95 + (y - 10) * 4 - 1.5 * x, 35, 150)[:, :, None]
    rgb[342:358, 315:385] = 42
    rgb[339:342, 315:385] = rgb[358:361, 315:385] = 150
    return rgb


def test_wooden_panel_between_the_same_two_edges_stays_a_portal():
    rgb = shadowed_passage()
    rgb[342:358, 315:385] = (130, 85, 50)
    draft = detect_draft(rgb, 70)
    (door,) = draft.portals
    assert door["position"] == pytest.approx((5, 5), abs=0.05)
    assert not ray_hits_walls(draft.structural_walls, (5, 4.6), (5, 5.4))


@pytest.mark.parametrize("transpose", [False, True])
def test_shadowed_crosswall_spans_the_passage_without_pinching_its_sides(transpose):
    rgb = shadowed_passage()
    draft = detect_draft(rgb.transpose(1, 0, 2) if transpose else rgb, 70)
    walls = [[(y, x) if transpose else (x, y) for x, y in line] for line in draft.structural_walls]
    assert not draft.portals
    assert any(
        abs(a[1] - 5) <= 0.05 and a[1] == b[1] and min(a[0], b[0]) < 4.5 and max(a[0], b[0]) > 5.5
        for line in walls
        for a, b in zip(line, line[1:], strict=False)
    )
    for side in (4.55, 5.45):
        assert ray_hits_walls(walls, (side, 4.8), (side, 5.2))
        assert not ray_hits_walls(walls, (side, 4.8), (side, 4.95))
        assert not ray_hits_walls(walls, (side, 5.05), (side, 5.2))


def test_floor_boundary_keeps_narrow_doored_corridor_connected():
    image = Image.new("RGB", (560, 400), (30, 30, 35))
    draw = ImageDraw.Draw(image)
    # Two 4x4 rooms connected by a 1-grid corridor with two dark wooden doors.
    draw.rectangle((40, 80, 200, 240), fill=(115, 108, 97))
    draw.rectangle((360, 80, 520, 240), fill=(115, 108, 97))
    draw.rectangle((200, 140, 360, 180), fill=(115, 108, 97))
    draw.rectangle((220, 140, 232, 180), fill=(72, 50, 35))
    draw.rectangle((328, 140, 340, 180), fill=(72, 50, 35))

    walls = open_and_detect(png(image), wall_strategy="floor-boundary")["structural_walls"]
    # Both corridor side walls must span the middle x=6..8 at y≈3.5 and y≈4.5.
    top_wall = any(
        min(ax, bx) <= 6.2 and max(ax, bx) >= 7.8 and abs((ay + by) / 2 - 3.4) <= 0.2
        for w in walls
        for (ax, ay), (bx, by) in zip(w["points"], w["points"][1:], strict=False)
    )
    bot_wall = any(
        min(ax, bx) <= 6.2 and max(ax, bx) >= 7.8 and abs((ay + by) / 2 - 4.6) <= 0.2
        for w in walls
        for (ax, ay), (bx, by) in zip(w["points"], w["points"][1:], strict=False)
    )
    assert top_wall and bot_wall


def test_floor_boundary_does_not_put_a_wall_on_floor_flush_with_the_map_edge():
    image = Image.new("RGB", (400, 400), (25, 25, 30))
    ImageDraw.Draw(image).rectangle((80, 0, 320, 240), fill=(200, 180, 140))

    walls = open_and_detect(png(image), wall_strategy="floor-boundary")["structural_walls"]
    assert {(2, 0), (8, 0), (2, 6), (8, 6)} <= corners(walls)
    for wall in walls:
        for (ax, ay), (bx, by) in zip(wall["points"], wall["points"][1:], strict=False):
            assert not (max(ay, by) < 0.1 and min(ax, bx) < 5 <= max(ax, bx))


def test_non_void_border_picks_paired_edges():
    result = open_and_detect(walled_room())
    assert result["auto_strategy"] == "paired-edges"
    assert result["strategy_used"] == "paired-edges"
    assert {(2, 2), (8, 2), (8, 8), (2, 8)} <= corners(result["structural_walls"])


def test_only_the_small_closed_loop_is_an_object_outline():
    image = Image.new("RGB", (560, 480), (200, 200, 200))
    draw = ImageDraw.Draw(image)
    ink = (25, 25, 30)
    draw.rectangle((72, 72, 167, 167), outline=ink, width=16)  # two-grid pillar
    draw.rectangle((272, 72, 447, 207), outline=ink, width=16)  # room
    draw.rectangle((80, 352, 119, 367), fill=ink)  # short isolated wall
    draw.rectangle((280, 312, 359, 327), fill=ink)  # short T
    draw.rectangle((312, 320, 327, 379), fill=ink)

    draft = open_and_detect(png(image), wall_strategy="paired-edges")
    (pillar,) = draft["object_outlines"]
    assert pillar["points"][0] == pillar["points"][-1]
    assert corners([pillar]) == {(2, 2), (2, 4), (4, 4), (4, 2)}
    walls = [w["points"] for w in draft["structural_walls"]]
    (room,) = [line for line in walls if line[0] == line[-1]]
    assert sorted(room[:-1]) == [[7, 2], [7, 5], [11, 2], [11, 5]]
    assert sorted(sorted(line) for line in walls if line != room) == [
        [[2, 9], [3, 9]],
        [[7, 8], [8, 8]],
        [[8, 8], [8, 9.5]],
        [[8, 8], [9, 8]],
    ]


def test_two_pillars_near_the_same_half_grid_point_stay_separate_outlines():
    pixels = np.full((400, 400, 3), 200, np.uint8)
    ink = (25, 25, 30)
    cv2.rectangle(pixels, (100, 100), (155, 160), ink, 5)
    diamond = np.array([(183, 140), (203, 160), (183, 180), (163, 160)])
    cv2.polylines(pixels, [diamond], True, ink, 5)

    draft = open_and_detect(png(Image.fromarray(pixels)), wall_strategy="paired-edges")
    assert draft["structural_walls"] == []
    first, second = (outline["points"] for outline in draft["object_outlines"])
    assert first[0] == first[-1] and second[0] == second[-1]
    assert not any(p in second for p in first)


def test_paired_edges_joins_thick_wall_centrelines_at_one_square_corner():
    image = Image.new("RGB", (400, 400), (200, 180, 140))
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 112, 207, 127), fill=(25, 25, 30))
    draw.rectangle((192, 120, 207, 319), fill=(25, 25, 30))

    walls = open_and_detect(png(image), wall_strategy="paired-edges")["structural_walls"]
    assert len(walls) == 1
    assert walls[0]["points"] == [[2, 3], [5, 3], [5, 8]]


def test_floor_boundary_snaps_both_arms_of_a_joined_corner_together():
    image = Image.new("RGB", (480, 480), (25, 25, 30))
    draw = ImageDraw.Draw(image)
    draw.rectangle((40, 40, 359, 359), fill=(200, 180, 140))
    draw.rectangle((80, 113, 206, 126), fill=(25, 25, 30))
    draw.rectangle((193, 120, 206, 319), fill=(25, 25, 30))

    walls = open_and_detect(png(image), wall_strategy="floor-boundary")["structural_walls"]
    turns = [
        (a, b)
        for wall in walls
        for a, p, b in zip(wall["points"], wall["points"][1:], wall["points"][2:], strict=False)
        if p == [5, 3]
    ]
    assert len(turns) == 1
    a, b = sorted(turns[0])
    assert a[0] < 3 and a[1] == 3
    assert b[0] == 5 and b[1] > 3


@pytest.mark.parametrize("half_width", [6, 7, 8])
def test_paired_edges_joins_a_partition_and_splits_the_cross_wall(half_width):
    image = Image.new("RGB", (400, 400), (200, 180, 140))
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 112, 319, 127), fill=(25, 25, 30))
    draw.rectangle((200 - half_width, 120, 199 + half_width, 319), fill=(25, 25, 30))

    walls = open_and_detect(png(image), wall_strategy="paired-edges")["structural_walls"]
    assert sorted(w["points"] for w in walls) == [
        [[2, 3], [5, 3]],
        [[5, 3], [5, 8]],
        [[5, 3], [8, 3]],
    ]


def partitions(start: int, strategy: str) -> list[dict]:
    """Three rooms, with a partition starting at or just short of the long wall."""
    image = Image.new("RGB", (288, 288), (25, 25, 30))
    draw = ImageDraw.Draw(image)
    draw.rectangle((48, 48, 239, 239), fill=(200, 180, 140))
    draw.rectangle((81, 44, 87, 241), fill=(25, 25, 30))
    draw.rectangle((start, 191, 246, 197), fill=(25, 25, 30))
    return post_redetect(png(image), 24, strategy).json()["structural_walls"]


def test_floor_boundary_keeps_all_three_arms_of_a_t_joined_after_snapping():
    walls = partitions(81, "floor-boundary")
    neighbours = [
        points[1]
        for w in walls
        for points in (w["points"], w["points"][::-1])
        if points[0] == [3.5, 8]
    ]
    assert len(neighbours) == 3
    assert any(x == 3.5 and y < 8 for x, y in neighbours)
    assert any(x == 3.5 and y > 8 for x, y in neighbours)
    assert any(x > 3.5 and y == 8 for x, y in neighbours)
    assert any(x > 9 and y == 8 for w in walls for x, y in w["points"])


@pytest.mark.parametrize("strategy", ["floor-boundary", "paired-edges"])
def test_door_sized_gap_between_a_partition_and_a_wall_stays_clear(strategy):
    walls = partitions(108, strategy)
    spans = [
        sorted((a, b))
        for wall in walls
        for a, b in zip(wall["points"], wall["points"][1:], strict=False)
    ]
    assert any(ax == bx == 3.5 and ay < 8 < by for (ax, ay), (bx, by) in spans)
    near_gap = [(ax, bx) for (ax, ay), (bx, by) in spans if max(abs(ay - 8), abs(by - 8)) < 0.2]
    assert any(4.4 < ax < 4.8 and bx > 9 for ax, bx in near_gap)
    assert all(bx < 4 or ax > 4 for ax, bx in near_gap)


def test_paired_edges_cannot_snap_a_gap_shut_beyond_the_thin_band_reach():
    image = Image.new("RGB", (400, 400), (200, 180, 140))
    draw = ImageDraw.Draw(image)
    draw.rectangle((193, 80, 198, 319), fill=(25, 25, 30))
    draw.rectangle((205, 197, 319, 202), fill=(25, 25, 30))

    walls = open_and_detect(png(image), wall_strategy="paired-edges")["structural_walls"]
    upright, partition = sorted(w["points"] for w in walls)
    assert upright[0][0] == upright[-1][0] < partition[0][0]
    assert upright[0][1] < partition[0][1] == partition[-1][1] < upright[-1][1]


def test_paired_edges_reject_a_rug_border_that_darkens_twice():
    image = Image.new("RGB", (400, 400), (220, 220, 220))
    image.paste((130, 130, 130), (0, 195, 400, 205))
    image.paste((40, 40, 40), (0, 205, 400, 400))

    draft = open_and_detect(png(image), wall_strategy="paired-edges")
    assert draft["structural_walls"] == draft["object_outlines"] == []


def test_paired_edges_keep_a_dark_wall_despite_a_darker_rim():
    # The rim darkens in the same direction as the first face, but the floor beyond is light.
    image = Image.new("RGB", (200, 200), (220, 220, 220))
    image.paste((130, 130, 130), (90, 0, 109, 200))
    image.paste((40, 40, 40), (109, 0, 111, 200))

    draft = open_and_detect(png(image), wall_strategy="paired-edges")
    (wall,) = draft["structural_walls"]
    assert sorted(wall["points"]) == [[2.5, 0], [2.5, 5]]


def test_paired_edges_keep_a_shaded_band_when_its_highlight_contradicts_the_steps():
    image = Image.new("RGB", (400, 400), (20, 20, 20))
    image.paste((80, 80, 80), (192, 0, 208, 400))
    image.paste((110, 110, 110), (208, 0, 400, 400))
    # The red highlight blends into the grey band in greyscale but is lighter than both sides.
    image.paste((255, 7, 0), (194, 0, 198, 400))

    draft = open_and_detect(png(image), wall_strategy="paired-edges")
    (wall,) = draft["structural_walls"]
    assert sorted(wall["points"]) == [[5, 0], [5, 10]]


@pytest.mark.parametrize("wall_colour", [(30, 30, 30), (245, 245, 245)])
def test_paired_edges_keep_the_wall_but_not_the_plank_seams(wall_colour):
    image = Image.new("RGB", (400, 400), (180, 160, 140))
    image.paste(wall_colour, (40, 75, 360, 85))
    for spacing, start in [(10, 120), (16, 260)]:
        for y in range(start, start + 100, spacing):
            image.paste((90, 70, 50), (0, y, 400, y + 2))

    draft = open_and_detect(png(image), wall_strategy="paired-edges")
    (wall,) = draft["structural_walls"]
    assert sorted(wall["points"]) == [[1, 2], [9, 2]]
    assert draft["object_outlines"] == []


def test_paired_edges_drop_near_floor_colour_but_keep_a_distinct_hue():
    # Equal grey levels between thin strokes; only the second band differs in colour.
    image = Image.new("RGB", (400, 400), (160, 160, 160))
    for x, fill in [(80, (164, 164, 164)), (240, (180, 150, 190))]:
        image.paste((45, 45, 45), (x - 8, 0, x + 8, 400))
        image.paste(fill, (x - 6, 0, x + 6, 400))
    for y in range(PPG, 400, PPG):
        image.paste((164, 164, 164), (234, y - 4, 246, y + 4))

    draft = open_and_detect(png(image), wall_strategy="paired-edges")
    (wall,) = draft["structural_walls"]
    assert sorted(wall["points"]) == [[6, 0], [6, 10]]
    assert draft["object_outlines"] == []


def test_forced_strategy_is_honoured():
    result = open_and_detect(void_room(), wall_strategy="paired-edges")
    assert result["auto_strategy"] == "floor-boundary"
    assert result["strategy_used"] == "paired-edges"


def test_detect_requires_the_battlemat_image():
    resp = client().post("/api/detect", data={"pixels_per_grid": str(PPG)})
    assert resp.status_code == 422


def test_detect_rejects_unknown_strategy():
    assert post_detect(void_room(), 40, wall_strategy="x").status_code == 422


@pytest.mark.parametrize(
    ("strategy", "mat"), [("floor-boundary", void_room), ("paired-edges", walled_room)]
)
def test_redetect_walls_returns_walls_and_no_lights(strategy, mat):
    resp = post_redetect(mat(), PPG, strategy)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"structural_walls", "object_outlines", "portals", "strategy_used"}
    assert body["strategy_used"] == strategy
    assert body["structural_walls"]


def doored_room() -> bytes:
    """void_room with a brown door bar laid across its top wall, from grid x=4 to x=5."""
    image = Image.open(io.BytesIO(void_room())).convert("RGB")
    ImageDraw.Draw(image).rectangle((160, 76, 200, 84), fill=(150, 90, 40))
    return png(image)


def test_floor_boundary_walls_never_lie_on_curved_floor():
    floor = (200, 180, 140)
    image = Image.new("RGB", (400, 400), (25, 25, 30))
    draw = ImageDraw.Draw(image)
    draw.ellipse((70, 90, 330, 310), fill=floor)
    draw.ellipse((150, 40, 260, 140), fill=floor)
    pixels = image.load()
    assert pixels is not None
    body = open_and_detect(png(image), wall_strategy="floor-boundary")
    assert body["structural_walls"]
    checked = 0
    for wall in body["structural_walls"]:
        for (ax, ay), (bx, by) in zip(wall["points"], wall["points"][1:], strict=False):
            n = max(2, int(2 * PPG * max(abs(bx - ax), abs(by - ay))))
            for i in range(n + 1):
                x = round((ax + (bx - ax) * i / n) * PPG)
                y = round((ay + (by - ay) * i / n) * PPG)
                assert pixels[x, y] != floor, (x, y)
                checked += 1
    assert checked > 100


def test_detect_returns_portals_and_cuts_walls_at_them():
    body = open_and_detect(doored_room(), wall_strategy="floor-boundary")
    assert len(body["portals"]) == 1
    portal = body["portals"][0]
    assert portal["closed"] is True and portal["freestanding"] is False
    assert [round(v) for p in portal["bounds"] for v in p] == [4, 2, 5, 2]
    ends = {tuple(p) for w in body["structural_walls"] for p in (w["points"][0], w["points"][-1])}
    assert all(tuple(b) in ends for b in portal["bounds"])
    assert all(
        abs(y - 2) <= 0.15
        for w in body["structural_walls"]
        for x, y in w["points"]
        if 3.5 <= x <= 5.5
    )


def test_doored_room_stays_one_continuous_perimeter_in_the_uvtt_file():
    image = doored_room()
    draft = open_and_detect(image, wall_strategy="floor-boundary")
    response = post_export(image, {"pixels_per_grid": PPG, **draft})
    assert response.status_code == 200, response.text
    uvtt = response.json()["file"]
    (perimeter,) = uvtt["line_of_sight"]
    (portal,) = uvtt["portals"]
    assert [perimeter[-1], perimeter[0]] == portal["bounds"]


def test_portal_cuts_only_the_nearer_face_of_a_thick_wall_without_a_dent():
    image = Image.new("RGB", (480, 400), (25, 25, 30))
    image.paste((200, 180, 140), (40, 40, 360, 188))
    image.paste((200, 180, 140), (80, 212, 400, 360))
    image.paste((95, 60, 32), (160, 199, 200, 205))  # nearer the lower room

    draft = open_and_detect(png(image), wall_strategy="floor-boundary")
    (portal,) = draft["portals"]
    a, b = portal["bounds"]
    assert a == pytest.approx([4, 5.2], abs=0.05)
    assert b == pytest.approx([5, 5.2], abs=0.05)
    assert portal["wall_ends"] == [False, False]
    assert portal["closed"] is True and portal["freestanding"] is False
    assert portal["rotation"] == 0
    spans = [
        sorted((p, q))
        for wall in draft["structural_walls"]
        for p, q in zip(wall["points"], wall["points"][1:], strict=False)
    ]
    assert any(p[0] < 3 and q[0] > 7 and 4.75 < p[1] == q[1] < 4.85 for p, q in spans)
    assert any(p[0] < 3 and p[1] == a[1] and q == a for p, q in spans)
    assert any(q[0] > 7 and q[1] == b[1] and p == b for p, q in spans)


def test_portal_between_short_joined_corners_is_freestanding_with_two_real_wall_ends():
    image = Image.new("RGB", (400, 400), (200, 200, 200))
    ink = (25, 25, 30)
    image.paste(ink, (80, 112, 168, 128))
    image.paste(ink, (152, 120, 168, 160))
    image.paste(ink, (152, 200, 168, 240))
    image.paste(ink, (80, 232, 168, 248))

    draft = post_redetect(png(image), PPG, "paired-edges").json()
    assert sorted(w["points"] for w in draft["structural_walls"]) == [
        [[2, 3], [4, 3], [4, 4]],
        [[2, 6], [4, 6], [4, 5]],
    ]
    (portal,) = draft["portals"]
    assert portal["bounds"] == [[4, 4], [4, 5]]
    assert portal["wall_ends"] == [True, True]
    assert portal["position"] == [4, 4.5]
    assert portal["rotation"] == pytest.approx(math.pi / 2)
    assert portal["closed"] is True and portal["freestanding"] is True


def test_bar_touching_two_different_walls_is_not_shortened_to_a_partial_cut():
    image = Image.new("RGB", (400, 400), (102, 102, 102))
    image.paste((30, 30, 30), (80, 112, 160, 128))
    image.paste((30, 30, 30), (192, 120, 208, 280))
    image.paste((150, 90, 40), (156, 116, 200, 124))

    draft = open_and_detect(png(image), wall_strategy="paired-edges")
    (portal,) = draft["portals"]
    a, b = portal["bounds"]
    assert a == pytest.approx([3.9, 3], abs=0.05)
    assert b == pytest.approx([5, 3], abs=0.05)
    assert portal["freestanding"] is True
    assert sorted(w["points"] for w in draft["structural_walls"]) == [
        [[2, 3], [4, 3]],
        [[5, 3], [5, 7]],
    ]


def test_cut_to_the_end_of_a_wall_keeps_only_the_original_end_glued():
    image = Image.new("RGB", (400, 400), (210, 210, 210))
    image.paste((102, 102, 102), (80, 112, 200, 128))
    image.paste((150, 90, 40), (159, 116, 200, 124))

    draft = open_and_detect(png(image), wall_strategy="paired-edges")
    (wall,) = draft["structural_walls"]
    (portal,) = draft["portals"]
    # With no second piece to rejoin, the editor needs the wall's actual end.
    assert wall["points"] == [[2, 3], [5, 3]]
    assert portal["bounds"] == [[4, 3], [5, 3]]
    assert portal["wall_ends"] == [False, True]
    assert portal["freestanding"] is False


def test_redetect_replaces_portals():
    first = post_redetect(doored_room(), PPG, "floor-boundary").json()
    again = post_redetect(doored_room(), PPG, "floor-boundary").json()
    assert len(first["portals"]) == len(again["portals"]) == 1


def test_redetect_walls_uses_the_grid_sent_with_the_request():
    resp = client().post(
        "/api/redetect-walls",
        files={"file": ("m.png", void_room())},
        data={"wall_strategy": "paired-edges"},
    )
    assert resp.status_code == 422
    coarse = post_redetect(void_room(), 80, "floor-boundary").json()
    assert {(1, 1), (4, 1), (4, 4), (1, 4)} <= corners(coarse["structural_walls"])
