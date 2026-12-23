import json
from pathlib import Path

import pytest
from benchmark_test_helpers import make_probe_report as _sample_report

from scripts.benchmark.probes import (
    PROBE_VERSION,
    ProbeError,
    evaluate_probes,
    load_probes,
    validate_probes,
)
from scripts.benchmark.runner import WALL_TOL, score_portals, score_walls


def _portal_probe(**overrides):
    probe = {
        "id": "portal-01",
        "case": "04-lake-tower",
        "kind": "portal",
        "from": [4.5, 1.0],
        "to": [4.5, 3.0],
        "expected": "operable",
    }
    probe.update(overrides)
    return probe


def test_load_probes_parses_valid_portal_probe_file(tmp_path: Path):
    path = tmp_path / "probes.json"
    payload = {
        "version": PROBE_VERSION,
        "probes": [_portal_probe(note="Front door must connect cleanly and open")],
    }
    path.write_text(json.dumps(payload), encoding="utf8")

    loaded = load_probes(path)
    assert loaded.version == PROBE_VERSION
    assert len(loaded.probes) == 1
    probe = loaded.probes[0]
    assert probe.id == "portal-01"
    assert probe.case == "04-lake-tower"
    assert probe.kind == "portal"
    assert probe.start == (4.5, 1.0)
    assert probe.end == (4.5, 3.0)
    assert probe.expected == "operable"
    assert probe.note == "Front door must connect cleanly and open"


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"expected": "blocked"}, "expected"),
        ({"expected": None}, "expected"),
        ({"from": [4.5, 2.0], "to": [4.5, 2.0]}, "zero-length"),
        ({"from": [True, 1.0]}, "coordinate"),
        ({"to": [float("nan"), 3.0]}, "coordinate|Non-finite"),
    ],
)
def test_validate_probes_rejects_invalid_portal_probe_definitions(overrides, match):
    with pytest.raises(ProbeError, match=match):
        validate_probes({"version": PROBE_VERSION, "probes": [_portal_probe(**overrides)]})


def _eval_portal(probe_dict: dict, walls: list, portals: list) -> dict:
    probes = validate_probes({"version": PROBE_VERSION, "probes": [probe_dict]}).for_case(
        probe_dict["case"]
    )
    return evaluate_probes(probes, structural_walls=walls, portals=portals)[0]


def test_portal_probe_passes_for_correctly_connected_portal():
    walls = [[(0.0, 2.0), (4.0, 2.0)], [(5.0, 2.0), (10.0, 2.0)]]
    # Even if a portal's default state is open, the two-state check tests closed and open.
    portals = [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": False}]
    result = _eval_portal(_portal_probe(), walls, portals)

    assert result["id"] == "portal-01"
    assert result["kind"] == "portal"
    assert result["passed"] is True
    assert result["actual"] == "operable"
    ev = result["evidence"]
    assert ev["portal_present"] is True
    assert ev["closed"]["actual"] == "blocked"
    assert ev["closed"]["passed"] is True
    assert ev["open"]["actual"] == "clear"
    assert ev["open"]["passed"] is True
    assert ev["failed_endpoints"] == []
    assert len(ev["endpoints"]) == 2
    assert all(ep["connected"] and ep["distance"] == pytest.approx(0.0) for ep in ev["endpoints"])


def test_portal_probe_passes_for_valid_t_junction_along_wall_segment():
    # Continuous vertical wall at x=4.0 (no point at (4, 2)) and diagonal wall on the right.
    walls = [
        [(4.0, 0.0), (4.0, 6.0)],
        [(5.5, 1.5), (7.5, 3.5)],  # passes through (6.0, 2.0) along segment interior
    ]
    portals = [{"bounds": [(4.0, 2.0), (6.0, 2.0)], "closed": True}]
    probe = _portal_probe(**{"from": [5.0, 1.0], "to": [5.0, 3.0]})

    result = _eval_portal(probe, walls, portals)
    assert result["passed"] is True
    assert result["actual"] == "operable"
    assert result["evidence"]["failed_endpoints"] == []
    assert all(ep["connected"] for ep in result["evidence"]["endpoints"])


def test_portal_probe_fails_for_detached_endpoint_despite_centre_match_and_wall_tolerance():
    # Gap of 0.15 grid is smaller than WALL_TOL (0.3) and PORTAL_TOL (0.75).
    key_walls = [[(0.0, 2.0), (4.0, 2.0)], [(5.0, 2.0), (10.0, 2.0)]]
    key_portals = [{"a": (4.0, 2.0), "b": (5.0, 2.0), "closed": True}]

    draft_walls = [[(0.0, 2.0), (3.85, 2.0)], [(5.0, 2.0), (10.0, 2.0)]]
    draft_portals = [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}]

    # Portal centre matches the key cleanly and wall score is still near-perfect.
    assert score_portals(draft_portals, key_portals) == {"scored": True, "tp": 1, "fp": 0, "fn": 0}
    assert score_walls(draft_walls, key_walls, key_portals, tol=WALL_TOL)["f1"] > 0.99

    result = _eval_portal(_portal_probe(), draft_walls, draft_portals)
    assert result["passed"] is False
    assert result["actual"] == "detached_endpoint"
    ev = result["evidence"]
    assert ev["portal_present"] is True
    assert ev["closed"]["passed"] is True
    assert ev["open"]["passed"] is True
    assert len(ev["failed_endpoints"]) == 1
    failed = ev["failed_endpoints"][0]
    assert failed["point"] == [4.0, 2.0]
    assert failed["nearest_wall_point"] == pytest.approx([3.85, 2.0])
    assert failed["distance"] == pytest.approx(0.15)
    assert "0.150" in result["summary"]


def test_portal_probe_fails_when_open_door_is_blocked_by_uncut_wall():
    # Uncut structural wall spans the entire doorway even though the portal matches the key.
    uncut_walls = [[(0.0, 2.0), (10.0, 2.0)]]
    key_portals = [{"a": (4.0, 2.0), "b": (5.0, 2.0), "closed": True}]
    draft_portals = [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}]

    assert score_portals(draft_portals, key_portals) == {"scored": True, "tp": 1, "fp": 0, "fn": 0}

    result = _eval_portal(_portal_probe(), uncut_walls, draft_portals)
    assert result["passed"] is False
    assert result["actual"] == "obstructed_open"
    ev = result["evidence"]
    assert ev["portal_present"] is True
    assert ev["closed"]["actual"] == "blocked"
    assert ev["closed"]["passed"] is True
    assert ev["open"]["actual"] == "blocked"
    assert ev["open"]["passed"] is False
    assert ev["open"]["intersections"] == [[4.5, 2.0]]
    assert ev["open"]["first_intersection"] == [4.5, 2.0]
    assert ev["failed_endpoints"] == []
    assert "open" in result["summary"].lower()
    assert "4.50" in result["summary"]


def test_portal_probe_reports_missing_expected_portal_explicitly():
    # Case 1: uncut wall with no portal detected at all.
    uncut = _eval_portal(_portal_probe(), [[(0.0, 2.0), (10.0, 2.0)]], [])
    assert uncut["passed"] is False
    assert uncut["actual"] == "missing_portal"
    assert uncut["evidence"]["portal_present"] is False
    assert uncut["evidence"]["open"]["passed"] is False
    assert "missing" in uncut["summary"].lower()

    # Case 2: open gap with no portal detected at all.
    gap = _eval_portal(
        _portal_probe(),
        [[(0.0, 2.0), (4.0, 2.0)], [(5.0, 2.0), (10.0, 2.0)]],
        [],
    )
    assert gap["passed"] is False
    assert gap["actual"] == "missing_portal"
    assert gap["evidence"]["portal_present"] is False
    assert gap["evidence"]["closed"]["passed"] is False
    assert "missing" in gap["summary"].lower()

    # Case 3: portal shifted away from crossing (within PORTAL_TOL by centre, misses crossing).
    shifted_portal = [{"bounds": [(4.7, 2.0), (5.7, 2.0)], "closed": True}]
    shifted = _eval_portal(
        _portal_probe(),
        [[(0.0, 2.0), (4.7, 2.0)], [(5.7, 2.0), (10.0, 2.0)]],
        shifted_portal,
    )
    assert shifted["passed"] is False
    assert shifted["actual"] == "missing_portal"
    assert shifted["evidence"]["portal_present"] is False


def test_render_overlay_marks_detached_endpoint_gap_and_obstructed_open_crossing():
    import numpy as np

    from scripts.benchmark.render import OVERLAY_COLORS, render_overlay

    ppg = 40.0
    rgb = np.full((10 * int(ppg), 10 * int(ppg), 3), 30, dtype=np.uint8)
    defect_rgb = np.asarray(OVERLAY_COLORS["defect"], dtype=np.uint8)
    marker_rgb = np.asarray(OVERLAY_COLORS["probe_marker"], dtype=np.uint8)

    # 1. Passing portal probe draws no defect or probe_marker pixels on the map area.
    ok_walls = [[(0.0, 2.0), (4.0, 2.0)], [(5.0, 2.0), (10.0, 2.0)]]
    ok_portals = [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}]
    ok_result = _eval_portal(_portal_probe(), ok_walls, ok_portals)
    ok_img = np.asarray(
        render_overlay(
            rgb,
            ppg=ppg,
            caption="ok",
            structural_walls=ok_walls,
            portals=ok_portals,
            probes=[ok_result],
        )
    )[:400, :400]
    assert not np.any(np.all(ok_img == defect_rgb, axis=-1))
    assert not np.any(np.all(ok_img == marker_rgb, axis=-1))

    # 2. Detached endpoint marks endpoint (defect) and gap segment (probe_marker) near (4, 2).
    gap_walls = [[(0.0, 2.0), (3.5, 2.0)], [(5.0, 2.0), (10.0, 2.0)]]
    gap_result = _eval_portal(_portal_probe(), gap_walls, ok_portals)
    gap_img = np.asarray(
        render_overlay(
            rgb,
            ppg=ppg,
            caption="detached",
            structural_walls=gap_walls,
            portals=ok_portals,
            probes=[gap_result],
        )
    )[:400, :400]
    # Near detached endpoint (4.0 * 40 = 160, 2.0 * 40 = 80) and gap (140..160, 80).
    ep_patch = gap_img[65:95, 135:175]
    assert np.any(np.all(ep_patch == defect_rgb, axis=-1))
    assert np.any(np.all(ep_patch == marker_rgb, axis=-1))

    # 3. Uncut wall blocking open door marks obstructed crossing (defect) and hit (probe_marker).
    uncut_walls = [[(0.0, 2.0), (10.0, 2.0)]]
    uncut_result = _eval_portal(_portal_probe(), uncut_walls, ok_portals)
    uncut_img = np.asarray(
        render_overlay(
            rgb,
            ppg=ppg,
            caption="obstructed",
            structural_walls=uncut_walls,
            portals=ok_portals,
            probes=[uncut_result],
        )
    )[:400, :400]
    # Crossing at x=4.5*40=180, y=40..120; intersection at (180, 80).
    crossing_patch = uncut_img[40:120, 170:190]
    assert np.any(np.all(crossing_patch == defect_rgb, axis=-1))
    hit_patch = uncut_img[72:88, 172:188]
    assert np.any(np.all(hit_patch == marker_rgb, axis=-1))


def test_compare_flags_portal_probe_regression_independently_of_portal_match_counts():
    from scripts.benchmark.compare import compare_reports, format_comparison

    probe = _portal_probe(id="north-door", case="05-bone-crypt")
    passing = _eval_portal(
        probe,
        [[(0.0, 2.0), (4.0, 2.0)], [(5.0, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}],
    )
    detached = _eval_portal(
        probe,
        [[(0.0, 2.0), (3.85, 2.0)], [(5.0, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}],
    )

    ref = _sample_report({"floor-boundary": [passing], "paired-edges": [passing]})
    cand = _sample_report({"floor-boundary": [detached], "paired-edges": [passing]})

    comp = compare_reports(ref, cand)
    assert comp["status"] == "regression"
    assert comp["exit_code"] == 1
    assert comp["summary"]["metrics_regressed"] == 0
    assert comp["summary"]["probes_regressed"] == 2  # floor-boundary and auto

    fb = comp["cases"][0]["strategies"]["floor-boundary"]
    assert fb["metrics"]["portals.tp"]["verdict"] == "unchanged"
    assert fb["probes_status"] == "regression"
    assert fb["probes"][0]["id"] == "north-door"
    assert fb["probes"][0]["verdict"] == "regressed"

    text = format_comparison(comp)
    assert "north-door" in text
    assert "REGRESSION" in text
    assert "0.150 grid" in text


def test_compare_surfaces_new_portal_subcheck_failure_when_already_failing():
    from scripts.benchmark.compare import compare_reports

    probe = _portal_probe(id="north-door", case="05-bone-crypt")
    # Reference: open crossing blocked by uncut wall, but both endpoints touch the wall.
    uncut_connected = _eval_portal(
        probe,
        [[(0.0, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}],
    )
    # Candidate: open crossing still blocked, AND one portal endpoint newly detached (y=2.2).
    uncut_and_detached = _eval_portal(
        probe,
        [[(0.0, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.2)], "closed": True}],
    )
    assert uncut_connected["passed"] is False
    assert uncut_and_detached["passed"] is False

    ref = _sample_report({"floor-boundary": [uncut_connected], "paired-edges": [uncut_connected]})
    cand = _sample_report(
        {"floor-boundary": [uncut_and_detached], "paired-edges": [uncut_connected]}
    )

    comp = compare_reports(ref, cand)
    assert comp["status"] == "regression"
    assert comp["exit_code"] == 1
    fb_probe = comp["cases"][0]["strategies"]["floor-boundary"]["probes"][0]
    assert fb_probe["verdict"] == "regressed"
    assert fb_probe["new_failures"]
    pe_probe = comp["cases"][0]["strategies"]["paired-edges"]["probes"][0]
    assert pe_probe["verdict"] == "existing_failure"


def test_compare_surfaces_second_detached_portal_endpoint_as_regression():
    from scripts.benchmark.compare import compare_reports

    probe = _portal_probe(id="north-door", case="05-bone-crypt")
    one_detached = _eval_portal(
        probe,
        [[(0.0, 2.0), (3.85, 2.0)], [(5.0, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}],
    )
    two_detached = _eval_portal(
        probe,
        [[(0.0, 2.0), (3.85, 2.0)], [(5.15, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}],
    )
    ref = _sample_report({"floor-boundary": [one_detached], "paired-edges": [one_detached]})
    cand = _sample_report({"floor-boundary": [two_detached], "paired-edges": [one_detached]})

    comp = compare_reports(ref, cand)
    assert comp["status"] == "regression"
    assert comp["exit_code"] == 1
    fb_probe = comp["cases"][0]["strategies"]["floor-boundary"]["probes"][0]
    assert fb_probe["verdict"] == "regressed"
    assert any("endpoint" in msg for msg in fb_probe["new_failures"])


def test_compare_flags_swapped_detached_portal_endpoint_as_regression():
    from scripts.benchmark.compare import compare_reports

    probe = _portal_probe(id="north-door", case="05-bone-crypt")
    left_detached = _eval_portal(
        probe,
        [[(0.0, 2.0), (3.85, 2.0)], [(5.0, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}],
    )
    right_detached = _eval_portal(
        probe,
        [[(0.0, 2.0), (4.0, 2.0)], [(5.15, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}],
    )
    right_detached_reversed = _eval_portal(
        probe,
        [[(0.0, 2.0), (4.0, 2.0)], [(5.15, 2.0), (10.0, 2.0)]],
        [{"bounds": [(5.0, 2.0), (4.0, 2.0)], "closed": True}],
    )

    ref = _sample_report({"floor-boundary": [left_detached], "paired-edges": [left_detached]})
    for candidate_probe in (right_detached, right_detached_reversed):
        cand = _sample_report(
            {"floor-boundary": [candidate_probe], "paired-edges": [left_detached]}
        )
        comp = compare_reports(ref, cand)
        assert comp["status"] == "regression"
        assert comp["exit_code"] == 1
        fb_probe = comp["cases"][0]["strategies"]["floor-boundary"]["probes"][0]
        assert fb_probe["verdict"] == "regressed"
        assert any("[5.0, 2.0]" in msg for msg in fb_probe["new_failures"])


def test_compare_ignores_reordered_portal_bounds_when_same_endpoint_detached():
    from scripts.benchmark.compare import compare_reports

    probe = _portal_probe(id="north-door", case="05-bone-crypt")
    left_detached = _eval_portal(
        probe,
        [[(0.0, 2.0), (3.85, 2.0)], [(5.0, 2.0), (10.0, 2.0)]],
        [{"bounds": [(4.0, 2.0), (5.0, 2.0)], "closed": True}],
    )
    left_detached_reversed = _eval_portal(
        probe,
        [[(0.0, 2.0), (3.85, 2.0)], [(5.0, 2.0), (10.0, 2.0)]],
        [{"bounds": [(5.0, 2.0), (4.0, 2.0)], "closed": True}],
    )
    left_detached_shifted = _eval_portal(
        probe,
        [[(0.0, 2.0), (3.85, 2.0)], [(5.02, 2.0), (10.0, 2.0)]],
        [{"bounds": [(5.02, 2.0), (3.98, 2.0)], "closed": True}],
    )

    ref = _sample_report({"floor-boundary": [left_detached], "paired-edges": [left_detached]})
    for candidate_probe in (left_detached_reversed, left_detached_shifted):
        cand = _sample_report(
            {"floor-boundary": [candidate_probe], "paired-edges": [left_detached]}
        )
        comp = compare_reports(ref, cand)
        assert comp["status"] == "pass"
        assert comp["exit_code"] == 0
        fb_probe = comp["cases"][0]["strategies"]["floor-boundary"]["probes"][0]
        assert fb_probe["verdict"] == "existing_failure"
        assert fb_probe["new_failures"] == []


def test_cli_compare_portal_endpoint_swap_exits_1_and_reordered_bounds_exits_0(
    tmp_path: Path, capsys, monkeypatch
):
    import numpy as np
    from PIL import Image

    import scripts.benchmark.runner as bench
    from map_to_uvtt.detection import WallDraft, WallStrategy
    from scripts.benchmark.runner import CASES, main

    case = CASES[4]  # 05-bone-crypt
    (tmp_path / case.image).parent.mkdir(parents=True, exist_ok=True)
    ppg = 40
    pixels = np.full((10 * ppg, 10 * ppg, 3), 20, np.uint8)
    pixels[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (190, 180, 160)
    Image.fromarray(pixels).save(tmp_path / case.image)

    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [
            [{"x": 0, "y": 2}, {"x": 4, "y": 2}],
            [{"x": 5, "y": 2}, {"x": 10, "y": 2}],
        ],
        "objects_line_of_sight": [],
        "portals": [{"bounds": [{"x": 4, "y": 2}, {"x": 5, "y": 2}], "closed": True}],
        "lights": [],
    }
    (tmp_path / case.key).write_text(json.dumps(key), encoding="utf8")

    probes_file = tmp_path / "portal_probes.json"
    probes_file.write_text(
        json.dumps(
            {
                "version": PROBE_VERSION,
                "probes": [
                    _portal_probe(
                        id="north-door",
                        case=case.id,
                        **{"from": [4.5, 1.0], "to": [4.5, 3.0]},
                    )
                ],
            }
        ),
        encoding="utf8",
    )

    def _draft(walls: list, bounds: list, strategy_name: WallStrategy) -> WallDraft:
        return WallDraft(
            structural_walls=walls,
            editor_walls=walls,
            object_outlines=[],
            portals=[{"bounds": bounds, "closed": True}],
            auto_strategy="floor-boundary",
            strategy_used=strategy_name,
        )

    state: dict[str, list] = {
        "walls": [[(0.0, 2.0), (3.85, 2.0)], [(5.0, 2.0), (10.0, 2.0)]],
        "bounds": [(4.0, 2.0), (5.0, 2.0)],
    }

    def fake_detect(rgb, grid_ppg, strategy: WallStrategy | None = None):
        name: WallStrategy = strategy or "floor-boundary"
        return _draft(state["walls"], state["bounds"], name)

    monkeypatch.setattr(bench, "detect_draft", fake_detect)

    ref_dir = tmp_path / "ref"
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--probes",
            str(probes_file),
            "--render",
            str(ref_dir),
            "--json",
        ]
    )
    capsys.readouterr()

    # Reordered bounds with the same physical left endpoint detached -> exit 0, no false failure.
    state["bounds"] = [(5.0, 2.0), (4.0, 2.0)]
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--probes",
            str(probes_file),
            "--compare",
            str(ref_dir),
            "--json",
        ]
    )
    reordered = json.loads(capsys.readouterr().out)
    assert reordered["status"] == "pass"
    assert reordered["exit_code"] == 0
    assert (
        reordered["cases"][0]["strategies"]["floor-boundary"]["probes"][0]["verdict"]
        == "existing_failure"
    )

    # Left-to-right detachment swap -> regression with exit 1.
    state["walls"] = [[(0.0, 2.0), (4.0, 2.0)], [(5.15, 2.0), (10.0, 2.0)]]
    state["bounds"] = [(4.0, 2.0), (5.0, 2.0)]
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--probes",
                str(probes_file),
                "--compare",
                str(ref_dir),
                "--json",
            ]
        )
    assert exc.value.code == 1
    swapped = json.loads(capsys.readouterr().out)
    assert swapped["status"] == "regression"
    fb_probe = swapped["cases"][0]["strategies"]["floor-boundary"]["probes"][0]
    assert fb_probe["verdict"] == "regressed"
    assert any("[5.0, 2.0]" in msg for msg in fb_probe["new_failures"])


def test_cli_portal_probes_render_compare_and_exit_codes(tmp_path: Path, capsys):
    import numpy as np
    from PIL import Image

    from scripts.benchmark.render import OVERLAY_COLORS
    from scripts.benchmark.runner import CASES, load_geometry, load_report, main

    case = CASES[4]  # 05-bone-crypt
    (tmp_path / case.image).parent.mkdir(parents=True, exist_ok=True)
    ppg = 40
    pixels = np.full((10 * ppg, 10 * ppg, 3), 20, np.uint8)
    pixels[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (190, 180, 160)
    pixels[76:85, 160:201] = (150, 90, 40)  # door at (4..5, 2)
    Image.fromarray(pixels).save(tmp_path / case.image)

    # Answer key has the door at (4..5, 2) with walls split cleanly around it.
    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [
            [{"x": 2, "y": 2}, {"x": 4, "y": 2}],
            [
                {"x": 5, "y": 2},
                {"x": 8, "y": 2},
                {"x": 8, "y": 8},
                {"x": 2, "y": 8},
                {"x": 2, "y": 2},
            ],
        ],
        "objects_line_of_sight": [],
        "portals": [{"bounds": [{"x": 4, "y": 2}, {"x": 5, "y": 2}], "closed": True}],
        "lights": [],
    }
    (tmp_path / case.key).write_text(json.dumps(key), encoding="utf8")

    probes_file = tmp_path / "portal_probes.json"
    probes_file.write_text(
        json.dumps(
            {
                "version": PROBE_VERSION,
                "probes": [
                    _portal_probe(
                        id="north-door",
                        case=case.id,
                        **{"from": [4.5, 1.0], "to": [4.5, 3.0]},
                    ),
                    # Expects a portal along the south wall where none exists -> missing portal.
                    _portal_probe(
                        id="missing-south-door",
                        case=case.id,
                        **{"from": [5.0, 7.0], "to": [5.0, 9.0]},
                    ),
                ],
            }
        ),
        encoding="utf8",
    )

    ref_dir = tmp_path / "ref"
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--probes",
            str(probes_file),
            "--render",
            str(ref_dir),
            "--json",
        ]
    )
    cli_payload = json.loads(capsys.readouterr().out)
    assert len(cli_payload) == 1
    fb_probes = {p["id"]: p for p in cli_payload[0]["strategies"]["floor-boundary"]["probes"]}
    assert fb_probes["missing-south-door"]["passed"] is False
    assert fb_probes["missing-south-door"]["actual"] == "missing_portal"

    # Saved report and geometry include portal probe results; answer key passes north-door.
    report = load_report(ref_dir)
    assert (
        report["cases"][0]["strategies"]["floor-boundary"]["probes"]
        == (cli_payload[0]["strategies"]["floor-boundary"]["probes"])
    )
    geom = load_geometry(ref_dir / report["cases"][0]["artifacts"]["geometry"])
    key_probes = {p["id"]: p for p in geom["key"]["probes"]}
    assert key_probes["north-door"]["passed"] is True
    assert key_probes["missing-south-door"]["passed"] is False

    # Rendered overlays align and mark the failed portal probe in defect color.
    case_dir = ref_dir / case.id
    fb_img = np.asarray(Image.open(case_dir / "floor-boundary.png").convert("RGB"))
    key_img = np.asarray(Image.open(case_dir / "key.png").convert("RGB"))
    assert fb_img.shape == key_img.shape
    defect_rgb = np.asarray(OVERLAY_COLORS["defect"], dtype=np.uint8)
    assert np.any(np.all(fb_img[:400, :400] == defect_rgb, axis=-1))

    # Self-comparison exits 0 while surfacing existing portal failure in text.
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--probes",
            str(probes_file),
            "--compare",
            str(ref_dir),
        ]
    )
    comp_text = capsys.readouterr().out
    assert "Overall: PASS" in comp_text
    assert "missing-south-door" in comp_text
    assert "EXISTING FAILURE" in comp_text

    # Flipping reference to passed triggers exit 1 regression.
    ref_report_path = ref_dir / "report.json"
    ref_data = json.loads(ref_report_path.read_text(encoding="utf8"))
    for p in ref_data["cases"][0]["strategies"]["floor-boundary"]["probes"]:
        if p["id"] == "missing-south-door":
            p["passed"] = True
            p["actual"] = "operable"
    ref_report_path.write_text(json.dumps(ref_data, indent=2), encoding="utf8")

    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--probes",
                str(probes_file),
                "--compare",
                str(ref_dir),
                "--json",
            ]
        )
    assert exc.value.code == 1
    reg = json.loads(capsys.readouterr().out)
    assert reg["status"] == "regression"
    assert reg["summary"]["probes_regressed"] >= 1
