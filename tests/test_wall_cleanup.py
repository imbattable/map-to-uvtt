import pytest

from map_to_uvtt.detection.common import WallBand
from map_to_uvtt.detection.wall_cleanup import clean_walls

W, H = 20.0, 20.0


def clean(segments, w=W, h=H):
    return clean_walls(segments, w, h)


def test_snaps_to_half_grid():
    structural, outlines = clean([((2.1, 3.0), (7.9, 3.05))])
    assert structural == [[(2.0, 3.0), (8.0, 3.0)]]
    assert outlines == []


def test_merges_collinear_fragments_and_doubled_faces():
    structural, outlines = clean(
        [((2.0, 3.0), (5.0, 3.0)), ((5.1, 3.0), (8.0, 3.0)), ((2.0, 3.2), (8.0, 3.2))]
    )
    assert structural == [[(2, 3), (8, 3)]]
    assert outlines == []


def test_short_but_nonzero_open_segments_stay_structural():
    structural, outlines = clean([((2.0, 2.0), (2.0, 2.0)), ((5.0, 5.0), (5.0, 5.5))])
    assert structural == [[(5.0, 5.0), (5.0, 5.5)]]
    assert outlines == []


def test_zero_length_after_snapping_is_dropped():
    structural, outlines = clean([((4.0, 4.0), (4.1, 4.05))])
    assert structural == [] and outlines == []


def test_clips_to_map_rectangle():
    structural, _ = clean([((-3.0, 5.0), (10.0, 5.0)), ((25.0, 1.0), (30.0, 1.0))])
    assert structural == [[(0.0, 5.0), (10.0, 5.0)]]


def test_clipping_at_the_map_edge_still_exposes_a_t_before_snapping():
    walls, _ = clean([((0, 1), (0, 9)), ((-2, 5), (12, 5))], w=9.9)
    assert len(walls) == 3
    assert all((0, 5) in wall for wall in walls)
    assert [(0, 5), (9.9, 5)] in walls


def test_joins_corners_into_polyline():
    structural, _ = clean([((2.0, 2.0), (10.0, 2.0)), ((10.0, 2.0), (10.0, 8.0))])
    assert len(structural) == 1
    assert sorted(structural[0]) == [(2.0, 2.0), (10.0, 2.0), (10.0, 8.0)]
    assert structural[0][1] == (10.0, 2.0)


def test_one_sided_nearest_end_stays_out_of_a_joined_corner():
    diagonal = ((4.79, 4.76), (8.79, 8.76))
    walls, _ = clean([diagonal, ((4.72, 4.72), (4.72, 9)), ((1, 4.7), (4.69, 4.7))])
    assert [(1, 4.7), (4.72, 4.7), (4.72, 9)] in walls
    assert list(diagonal) in walls


def test_an_end_resting_on_a_wall_side_is_not_a_dangling_partner():
    walls, _ = clean([((1, 5.2), (9, 5.2)), ((5.2, 5.2), (5.2, 9)), ((5.25, 5.29), (9.25, 9.29))])
    assert sum((5.2, 5.2) in wall for wall in walls) == 3


def test_near_parallel_ends_do_not_make_a_corner():
    walls, _ = clean([((1, 5.21), (5.17, 5.21)), ((5.27, 5.214), (10.27, 5.55))])
    assert len(walls) == 2
    assert {(5.17, 5.21), (5.27, 5.214)} <= {p for wall in walls for p in wall}


def test_without_thickness_a_t_can_reach_the_fallback_limit():
    walls, _ = clean([((1, 5.25), (9, 5.25)), ((5.2, 5.4), (5.2, 9))])
    assert len(walls) == 3
    assert all((5.2, 5.25) in wall for wall in walls)


def test_an_open_crossbar_anchored_to_two_uprights_accepts_a_t():
    walls, _ = clean([((2, 2), (2, 8)), ((8, 2), (8, 8)), ((2, 5), (8, 5)), ((5, 5.1), (5, 8))])
    assert sorted(sorted(wall) for wall in walls if (5, 5) in wall) == [
        [(2, 5), (5, 5)],
        [(5, 5), (5, 8)],
        [(5, 5), (8, 5)],
    ]


def test_floor_blocks_the_whole_joined_run_but_not_safe_snaps_on_the_other_axis():
    walls, _ = clean_walls(
        [((1.1, 5.12), (4.99, 5.12)), ((5.1, 5.2), (5.1, 8.95))],
        W,
        H,
        blocked=lambda s: min(p[1] for p in s) < 5.05,
    )
    assert walls == [[(1, 5.12), (5, 5.12), (5, 9)]]


@pytest.mark.parametrize(
    ("thickness", "reach"), [(None, 0.15), (0.12, 0.09), (0.4, 0.3), (0.8, 0.4)]
)
def test_each_arm_must_reach_the_crossing_even_when_both_ends_would_snap_together(thickness, reach):
    def corner(gap):
        horizontal = ((2, 4.92), (5.05 - gap, 4.92))
        arm = horizontal if thickness is None else WallBand(horizontal, thickness)
        walls, _ = clean([arm, ((5.05, 5.06), (5.05, 9))])
        return walls

    assert corner(reach) == [[(2, 5), (5, 5), (5, 9)]]
    first, second = corner(reach + 0.001)
    assert set(first).isdisjoint(second)


def test_a_thin_wall_cannot_snap_through_a_diagonal_just_beyond_reach():
    # The diagonal crosses x=5 at y=5.02, 0.12 grid away from a band with 0.09 reach.
    walls, _ = clean([WallBand(((5, 5.14), (5, 8)), 0.12), ((2, 3.22), (8, 6.82))])
    assert [(5, 5.14), (5, 8)] in walls


def test_closed_loop_becomes_closed_polyline():
    room = [
        ((2.0, 2.0), (10.0, 2.0)),
        ((10.0, 2.0), (10.0, 8.0)),
        ((10.0, 8.0), (2.0, 8.0)),
        ((2.0, 8.0), (2.0, 2.0)),
    ]
    structural, _ = clean(room)
    assert len(structural) == 1
    assert structural[0][0] == structural[0][-1]
    assert len(structural[0]) == 5


def test_splits_at_junctions():
    structural, _ = clean(
        [((2.0, 5.0), (10.0, 5.0)), ((10.0, 5.0), (18.0, 5.0)), ((10.0, 5.0), (10.0, 12.0))]
    )
    assert len(structural) == 3
    assert all(10.0 in (w[0][0], w[-1][0]) and 5.0 in (w[0][1], w[-1][1]) for w in structural)


def test_small_free_standing_group_is_object_outline():
    pillar = [
        ((5.0, 5.0), (6.0, 5.0)),
        ((6.0, 5.0), (6.0, 6.0)),
        ((6.0, 6.0), (5.0, 6.0)),
        ((5.0, 6.0), (5.0, 5.0)),
    ]
    structural, outlines = clean(pillar)
    assert structural == []
    assert len(outlines) == 1 and outlines[0][0] == outlines[0][-1]


def test_a_dangling_end_near_a_closed_pillar_cannot_pull_it_into_the_wall():
    pillar = [(5.2, 5), (6.2, 5), (6.2, 6), (5.2, 6), (5.2, 5)]
    wall = ((2, 5.5), (5.16, 5.5))
    walls, outlines = clean([wall, *zip(pillar, pillar[1:], strict=False)])
    assert walls == [list(wall)]
    assert len(outlines) == 1 and set(outlines[0]) == set(pillar)


def test_group_longer_than_two_grid_is_structural():
    structural, outlines = clean([((5.0, 5.0), (7.5, 5.0))])
    assert structural == [[(5.0, 5.0), (7.5, 5.0)]]
    assert outlines == []


def test_stub_attached_to_room_stays_structural():
    room = [
        ((2.0, 2.0), (10.0, 2.0)),
        ((10.0, 2.0), (10.0, 8.0)),
        ((10.0, 8.0), (2.0, 8.0)),
        ((2.0, 8.0), (2.0, 2.0)),
        ((2.0, 5.0), (3.0, 5.0)),
    ]
    structural, outlines = clean(room)
    assert outlines == []
    assert [(2.0, 5.0), (3.0, 5.0)] in structural
