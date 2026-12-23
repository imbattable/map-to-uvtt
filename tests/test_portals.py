import json
import math
from pathlib import Path

import numpy as np
import pytest

from map_to_uvtt.detection.common import Polyline
from map_to_uvtt.detection.portals import place_candidates, place_portals

PPG = 40
BROWN = (150, 90, 40)


def floor() -> np.ndarray:
    return np.full((400, 400, 3), (200, 200, 200), dtype=np.uint8)


def with_bar(rgb: np.ndarray, x0: float, x1: float, y: float, thickness: float = 0.2):
    half = thickness * PPG / 2
    rgb[int(y * PPG - half) : int(y * PPG + half), int(x0 * PPG) : int(x1 * PPG)] = BROWN
    return rgb


def close(a, b, tol=0.15):
    return math.dist(a, b) <= tol


def test_door_bar_across_a_wall_cuts_it_and_snaps_bounds():
    rgb = with_bar(floor(), 4, 5, 5)
    draft = place_portals(rgb, PPG, [[(1.0, 5.0), (9.0, 5.0)]])
    walls, portals = draft.drawn_walls, draft.portals

    assert len(portals) == 1
    portal = portals[0]
    assert portal["closed"] is True
    assert portal["freestanding"] is False
    a, b = portal["bounds"]
    assert close(a, (4, 5)) and close(b, (5, 5))
    assert close(portal["position"], (4.5, 5))
    assert portal["rotation"] == pytest.approx(0, abs=0.1)

    assert len(walls) == 2
    left, right = sorted(walls, key=lambda w: w[0])
    assert left[0] == (1.0, 5.0) and right[-1] == (9.0, 5.0)
    assert left[-1] == a and right[0] == b


@pytest.mark.parametrize(("end_y", "cut_y"), [(5, 5), (5.5, 5.3)])
def test_nearest_straight_host_can_span_an_intermediate_point_but_not_a_corner(end_y, cut_y):
    far = [(1.0, 5.3), (9.0, 5.3)]
    near = [(9, end_y), (4.5, 5), (1, 5)]
    draft = place_portals(with_bar(floor(), 4, 5, 5), PPG, [far, near])
    walls = draft.drawn_walls
    (portal,) = draft.portals
    a, b = portal["bounds"]
    assert portal["freestanding"] is False
    assert a[0] < b[0] and a[1] == b[1] == cut_y
    untouched = far if cut_y == 5 else near
    assert untouched in walls
    assert sorted(sorted(w) for w in walls if w != untouched) == [
        [(1, cut_y), a],
        [b, (9, cut_y)],
    ]


def test_bar_not_touching_walls_at_both_ends_is_not_a_portal():
    rgb = with_bar(floor(), 4, 5, 7)
    draft = place_portals(rgb, PPG, [[(1.0, 5.0), (9.0, 5.0)]])
    assert draft.portals == []
    assert draft.drawn_walls == [[(1.0, 5.0), (9.0, 5.0)]]


def test_one_cell_gap_between_collinear_walls_is_a_portal():
    walls_in = [[(1.0, 5.0), (4.0, 5.0)], [(5.0, 5.0), (9.0, 5.0)]]
    draft = place_portals(floor(), PPG, walls_in)
    walls, portals = draft.drawn_walls, draft.portals

    assert len(portals) == 1
    a, b = portals[0]["bounds"]
    assert close(a, (4, 5), 1e-6) and close(b, (5, 5), 1e-6)
    assert portals[0]["closed"] is True
    assert walls == walls_in


def test_gap_cannot_cut_away_a_nearby_wall_from_one_open_end_to_the_other():
    walls_in = [[(1, 5), (4, 5)], [(5, 5), (9, 5)], [(4, 5.25), (5, 5.25)]]
    draft = place_portals(floor(), PPG, walls_in)

    (portal,) = draft.portals
    assert portal["bounds"] == [(4, 5), (5, 5)]
    assert portal["freestanding"] is True
    assert draft.drawn_walls == walls_in


def test_wide_gap_is_not_a_portal():
    walls_in = [[(1.0, 5.0), (3.0, 5.0)], [(6.0, 5.0), (9.0, 5.0)]]
    assert place_portals(floor(), PPG, walls_in).portals == []


def test_flared_corridor_entrance_is_not_a_gap_portal():
    walls = [
        [(1, 5), (4, 5), (4.6, 4.6), (4.2, 4.3), (4.2, 3)],
        [(9, 5), (5.5, 5), (4.9, 4.6), (5.3, 4.3), (5.3, 3)],
    ]
    assert place_portals(floor(), PPG, walls).portals == []


def test_recessed_door_with_outward_steps_is_not_a_corridor_mouth():
    walls = [
        [(1, 5), (4, 5), (4, 4.5), (3.3, 4.5), (3.3, 2)],
        [(9, 5), (5, 5), (5, 4.5), (5.7, 4.5), (5.7, 2)],
    ]
    draft = place_portals(with_bar(floor(), 4, 5, 5), PPG, walls, require_wood_gap=True)
    (door,) = draft.portals
    assert door["bounds"] == [(4, 5), (5, 5)]


def test_gap_with_a_wall_across_its_middle_is_not_a_portal():
    walls_in = [[(1.0, 5.0), (4.0, 5.0)], [(5.0, 5.0), (9.0, 5.0)], [(4.5, 4.0), (4.5, 6.0)]]
    assert place_portals(floor(), PPG, walls_in).portals == []


def test_gap_beside_a_short_fragment_is_not_a_portal():
    walls_in = [[(1.0, 5.0), (4.0, 5.0)], [(5.0, 5.0), (5.2, 5.0)]]
    assert place_portals(floor(), PPG, walls_in).portals == []


def test_open_corridor_mouth_is_not_a_portal():
    walls_in = [
        [(1.0, 5.0), (4.0, 5.0), (4.0, 2.0)],
        [(5.0, 2.0), (5.0, 5.0), (9.0, 5.0)],
    ]
    assert place_portals(floor(), PPG, walls_in).portals == []


def test_only_marked_connector_on_warm_stone_gets_a_door():
    rgb = np.full_like(floor(), (150, 125, 92))
    with_bar(rgb, 3.1, 3.9, 4.5)
    walls: list[Polyline] = [
        [(1, 5), (3, 5), (3, 2)],
        [(4, 2), (4, 5), (6, 5), (6, 2)],
        [(7, 2), (7, 5), (9, 5)],
    ]
    draft = place_portals(rgb, PPG, walls, void_connectors=True)
    (door,) = draft.portals
    assert close(door["position"], (3.5, 4.5))
    assert door["freestanding"] and door["closed"]
    left, right = door["bounds"]
    assert left[0] == 3 and right[0] == 4
    assert left[1] == right[1]
    assert draft.drawn_walls == walls


def test_bar_attaches_to_jamb_tips_even_when_they_end_just_short_of_its_axis():
    rgb = with_bar(floor(), 3.1, 3.9, 4.5)
    walls: list[Polyline] = [[(3, 2), (3, 4.45)], [(4, 2), (4, 4.45)]]
    (door,) = place_portals(rgb, PPG, walls, void_connectors=True).portals
    assert door["bounds"] == [(3, 4.45), (4, 4.45)]


def test_connector_snapped_to_jamb_tips_does_not_cut_a_parallel_wall():
    rgb = with_bar(floor(), 3.1, 3.9, 4.5)
    walls: list[Polyline] = [
        [(3, 2), (3, 4.45)],
        [(4, 2), (4, 4.45)],
        [(1, 4.15), (9, 4.15)],
    ]
    draft = place_portals(rgb, PPG, walls, void_connectors=True)
    (door,) = draft.portals
    assert draft.drawn_walls == draft.editor_walls == walls
    assert door["freestanding"]
    assert door["bounds"] == [(3, 4.45), (4, 4.45)]


def test_warm_floor_trim_between_returns_cannot_cut_a_parallel_wall():
    rgb = with_bar(np.full_like(floor(), (150, 125, 92)), 3.1, 3.9, 4.5)
    walls: list[Polyline] = [
        [(3, 2), (3, 4.5)],
        [(4, 2), (4, 4.5)],
        [(1, 4.8), (9, 4.8)],
    ]
    draft = place_portals(rgb, PPG, walls, void_connectors=True)
    assert draft.portals == []
    assert draft.drawn_walls == walls


def test_doorway_through_thick_wall_is_still_a_portal():
    walls_in = [
        [(1.0, 5.0), (4.0, 5.0), (4.0, 4.6), (1.0, 4.6)],
        [(9.0, 4.6), (5.0, 4.6), (5.0, 5.0), (9.0, 5.0)],
    ]
    portals = place_portals(floor(), PPG, walls_in).portals
    assert len(portals) == 1
    assert portals[0]["bounds"] == [(4.0, 5.0), (5.0, 5.0)] or portals[0]["bounds"] == [
        (4.0, 4.6),
        (5.0, 4.6),
    ]


def test_opposite_faces_of_closed_pillar_loop_are_not_a_portal():
    # Diagonal pillar whose opposite faces are nearly collinear with a ~1-cell gap across its body.
    pillar = [
        (2.0, 5.0),
        (2.1, 5.4),
        (2.6, 5.3),
        (3.4, 4.4),
        (3.8, 3.8),
        (4.5, 3.3),
        (4.4, 2.9),
        (3.7, 2.5),
        (3.1, 3.0),
        (2.8, 4.4),
        (2.0, 5.0),
    ]
    assert place_portals(floor(), PPG, [pillar]).portals == []


def test_same_face_doorway_on_closed_room_loop_is_still_a_portal():
    # Single closed loop tracing two rooms connected by a 1-cell doorway through a thin wall.
    loop = [
        (1.0, 5.0),
        (4.0, 5.0),
        (4.0, 4.6),
        (1.0, 4.6),
        (1.0, 1.0),
        (9.0, 1.0),
        (9.0, 4.6),
        (5.0, 4.6),
        (5.0, 5.0),
        (9.0, 5.0),
        (9.0, 9.0),
        (1.0, 9.0),
        (1.0, 5.0),
    ]
    portals = place_portals(floor(), PPG, [loop]).portals
    assert len(portals) == 1
    assert portals[0]["bounds"] in ([(4.0, 5.0), (5.0, 5.0)], [(4.0, 4.6), (5.0, 4.6)])


def test_reordering_independent_walls_preserves_genuine_gap_and_rejects_pillar_faces():
    pillar = [
        (2.0, 5.0),
        (2.1, 5.4),
        (2.6, 5.3),
        (3.4, 4.4),
        (3.8, 3.8),
        (4.5, 3.3),
        (4.4, 2.9),
        (3.7, 2.5),
        (3.1, 3.0),
        (2.8, 4.4),
        (2.0, 5.0),
    ]
    left_wall = [(1.0, 8.0), (4.0, 8.0)]
    right_wall = [(5.0, 8.0), (9.0, 8.0)]
    rgb = floor()

    orderings = [
        [pillar, left_wall, right_wall],
        [left_wall, pillar, right_wall],
        [right_wall, left_wall, pillar],
    ]
    baseline = place_portals(rgb, PPG, orderings[0])
    assert len(baseline.portals) == 1
    assert baseline.portals[0]["bounds"] == [(4.0, 8.0), (5.0, 8.0)]

    for walls in orderings[1:]:
        draft = place_portals(rgb, PPG, walls)
        assert draft.portals == baseline.portals
        assert len(draft.drawn_walls) == len(walls)
        assert len(draft.editor_walls) == len(walls)


def _normalise_polylines(lines: list[Polyline]) -> list[tuple[tuple[float, float], ...]]:
    normalised = []
    for line in lines:
        pts = tuple((round(float(x), 4), round(float(y), 4)) for x, y in line)
        rev = tuple(reversed(pts))
        normalised.append(min(pts, rev))
    return sorted(normalised)


_CONTRACT = json.loads(
    (Path(__file__).parent / "fixtures" / "portal_cut_contract.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", _CONTRACT["cases"], ids=lambda c: c["name"])
def test_portal_cut_contract_python(case: dict):
    walls: list[Polyline] = [[(float(x), float(y)) for x, y in wall] for wall in case["walls"]]
    candidates = [
        ((float(a[0]), float(a[1])), (float(b[0]), float(b[1]))) for a, b in case["portals"]
    ]
    result = place_candidates(walls, candidates)

    expected_bounds = case.get("expected_portal_bounds", case["portals"])
    assert _normalise_polylines([p["bounds"] for p in result.portals]) == _normalise_polylines(
        expected_bounds
    )
    assert [p["freestanding"] for p in result.portals] == case["expected_freestanding"]
    assert _normalise_polylines(result.drawn_walls) == _normalise_polylines(
        case["expected_drawn_walls"]
    )
    assert _normalise_polylines(result.editor_walls) == _normalise_polylines(
        case["expected_editor_walls"]
    )
