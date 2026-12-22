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
from scripts.benchmark.runner import WALL_TOL, score_walls


def _visibility_probe(**overrides):
    probe = {
        "id": "vp-north-brick",
        "case": "05-bone-crypt",
        "kind": "visibility",
        "viewpoint": [5.0, 5.0],
        "portals": "closed",
        "faces": [{"from": [3.0, 2.0], "to": [7.0, 3.0]}],
        "min_visible_fraction": 0.8,
        "beyond": [[5.0, 1.5]],
        "sample_step": 0.25,
    }
    probe.update(overrides)
    return probe


def test_load_probes_parses_valid_visibility_probe(tmp_path: Path):
    path = tmp_path / "probes.json"
    payload = {
        "version": PROBE_VERSION,
        "probes": [_visibility_probe(note="North painted brickwork")],
    }
    path.write_text(json.dumps(payload), encoding="utf8")

    loaded = load_probes(path)
    assert len(loaded.probes) == 1
    vp = loaded.probes[0]
    assert vp.id == "vp-north-brick"
    assert vp.case == "05-bone-crypt"
    assert vp.kind == "visibility"
    assert vp.viewpoint == (5.0, 5.0)
    assert vp.portals == "closed"
    assert len(vp.faces) == 1
    assert vp.faces[0].start == (3.0, 2.0)
    assert vp.faces[0].end == (7.0, 3.0)
    assert vp.min_visible_fraction == pytest.approx(0.8)
    assert vp.beyond == ((5.0, 1.5),)
    assert vp.sample_step == pytest.approx(0.25)
    assert vp.note == "North painted brickwork"


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"viewpoint": [1.0]}, "viewpoint"),
        ({"portals": "ajar"}, "portals"),
        ({"portals": "default"}, "portals"),
        ({"faces": []}, "faces"),
        ({"faces": [{"from": [3.0, 2.0], "to": [3.0, 2.0]}]}, "zero-size"),
        ({"min_visible_fraction": -0.1}, "min_visible_fraction"),
        ({"min_visible_fraction": 1.2}, "min_visible_fraction"),
        ({"min_visible_fraction": True}, "min_visible_fraction"),
        ({"beyond": "not-a-list"}, "beyond"),
        ({"sample_step": 0.0}, "sample_step"),
    ],
)
def test_validate_probes_rejects_invalid_visibility_probe(overrides, match):
    with pytest.raises(ProbeError, match=match):
        validate_probes({"version": PROBE_VERSION, "probes": [_visibility_probe(**overrides)]})


def test_validate_probes_and_fog_render_reject_normalized_folder_collisions(tmp_path: Path):
    import numpy as np

    from scripts.benchmark.render import render_case_fog_previews
    from scripts.benchmark.visibility import VisibilityProbe

    # 1. Case-insensitive collision in the same case -> ProbeError.
    with pytest.raises(ProbeError, match="collision"):
        validate_probes(
            {
                "version": PROBE_VERSION,
                "probes": [
                    _visibility_probe(id="VP-North"),
                    _visibility_probe(id="vp-north"),
                ],
            }
        )

    # 2. Punctuation-normalized collision in the same case -> ProbeError.
    with pytest.raises(ProbeError, match="collision"):
        validate_probes(
            {
                "version": PROBE_VERSION,
                "probes": [
                    _visibility_probe(id="vp/1"),
                    _visibility_probe(id="vp:1"),
                ],
            }
        )

    # 3. Direct render_case_fog_previews call also rejects normalized collisions.
    vp1 = validate_probes(
        {"version": PROBE_VERSION, "probes": [_visibility_probe(id="VP-A")]}
    ).probes[0]
    vp2 = validate_probes(
        {"version": PROBE_VERSION, "probes": [_visibility_probe(id="vp-a")]}
    ).probes[0]
    assert isinstance(vp1, VisibilityProbe) and isinstance(vp2, VisibilityProbe)
    rgb = np.zeros((40, 40, 3), dtype=np.uint8)
    geometry = {
        "case_id": "05-bone-crypt",
        "auto_strategy": "floor-boundary",
        "confirmed_grid": {"pixels_per_grid": 4.0, "map_size": {"x": 10, "y": 10}},
        "key": {"structural_walls": [], "portals": [], "probes": []},
        "strategies": {
            "floor-boundary": {"structural_walls": [], "portals": [], "probes": []},
            "paired-edges": {"structural_walls": [], "portals": [], "probes": []},
        },
    }
    with pytest.raises(ValueError, match="collision"):
        render_case_fog_previews(tmp_path / "case", rgb, geometry, [vp1, vp2])


def test_fog_previews_apply_explicit_common_portal_state_despite_differing_defaults(tmp_path: Path):
    import numpy as np
    from PIL import Image

    from scripts.benchmark.render import render_case_fog_previews
    from scripts.benchmark.visibility import VisibilityProbe

    # Simulate 04-lake-tower: answer key portal has closed=False, draft portal has closed=True.
    walls = [[(2.0, 3.0), (4.0, 3.0)], [(6.0, 3.0), (8.0, 3.0)]]
    key_portals = [{"bounds": [(4.0, 3.0), (6.0, 3.0)], "closed": False}]
    draft_portals = [{"bounds": [(4.0, 3.0), (6.0, 3.0)], "closed": True}]

    vp = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _visibility_probe(
                    id="vp-shared-closed",
                    portals="closed",
                    faces=[{"from": [4.2, 2.2], "to": [5.8, 2.8]}],
                )
            ],
        }
    ).probes[0]
    assert isinstance(vp, VisibilityProbe)

    ppg = 20.0
    rgb = np.full((10 * int(ppg), 10 * int(ppg), 3), (180, 180, 180), dtype=np.uint8)
    geometry = {
        "case_id": "04-lake-tower",
        "auto_strategy": "paired-edges",
        "confirmed_grid": {"pixels_per_grid": ppg, "map_size": {"x": 10, "y": 10}},
        "key": {"structural_walls": walls, "portals": key_portals, "probes": []},
        "strategies": {
            "floor-boundary": {"structural_walls": walls, "portals": draft_portals, "probes": []},
            "paired-edges": {"structural_walls": walls, "portals": draft_portals, "probes": []},
        },
    }
    case_dir = tmp_path / "04-lake-tower"
    render_case_fog_previews(case_dir, rgb, geometry, [vp])
    key_px = np.asarray(Image.open(case_dir / "fog" / "vp-shared-closed" / "key.png"))
    fb_px = np.asarray(Image.open(case_dir / "fog" / "vp-shared-closed" / "floor-boundary.png"))
    # Map pixels (above legend) must be identical because both apply portals="closed".
    assert np.array_equal(key_px[: rgb.shape[0]], fb_px[: rgb.shape[0]])


def test_visibility_probe_hidden_at_base_vs_revealed_at_far_edge_independent_of_key_f1():
    # Answer key puts the structural wall at the base of the painted face (y=3.0).
    base_wall = [[(2.0, 3.0), (8.0, 3.0)]]
    # Moving the structural wall to the far edge (y=2.0) reveals the painted face
    # while lowering wall F1 against the base-wall key.
    far_edge_wall = [[(2.0, 2.0), (8.0, 2.0)]]

    assert score_walls(base_wall, base_wall, [], tol=WALL_TOL)["f1"] == pytest.approx(1.0)
    assert score_walls(far_edge_wall, base_wall, [], tol=WALL_TOL)["f1"] == pytest.approx(0.0)

    probes = validate_probes({"version": PROBE_VERSION, "probes": [_visibility_probe()]}).for_case(
        "05-bone-crypt"
    )

    (at_base,) = evaluate_probes(probes, structural_walls=base_wall, portals=[])
    assert at_base["passed"] is False
    assert at_base["actual"] == "hidden"
    ev_base = at_base["evidence"]
    assert ev_base["visible_fraction"] == pytest.approx(0.0)
    assert ev_base["min_visible_fraction"] == pytest.approx(0.8)
    assert ev_base["face_passed"] is False
    assert ev_base["beyond_passed"] is True
    assert ev_base["face_samples_hidden"] == ev_base["face_samples_total"]
    assert len(ev_base["failed_face_samples"]) == ev_base["face_samples_total"]

    (at_far_edge,) = evaluate_probes(probes, structural_walls=far_edge_wall, portals=[])
    assert at_far_edge["passed"] is True
    assert at_far_edge["actual"] == "pass"
    ev_far = at_far_edge["evidence"]
    assert ev_far["visible_fraction"] == pytest.approx(1.0)
    assert ev_far["face_passed"] is True
    assert ev_far["beyond_passed"] is True
    assert ev_far["beyond_hidden"] == 1
    assert ev_far["beyond_leaked"] == 0
    assert ev_far["failed_face_samples"] == []


def test_visibility_probe_fails_when_visibility_leaks_beyond_wall():
    # Far-edge wall reveals the painted face, but a small gap at x=5.0 leaks to (5.0, 1.5).
    gapped_wall = [[(2.0, 2.0), (4.85, 2.0)], [(5.15, 2.0), (8.0, 2.0)]]
    probes = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [_visibility_probe(beyond=[[5.0, 1.5], [3.5, 1.5]])],
        }
    ).for_case("05-bone-crypt")

    (result,) = evaluate_probes(probes, structural_walls=gapped_wall, portals=[])
    assert result["passed"] is False
    assert result["actual"] == "leaked"
    ev = result["evidence"]
    assert ev["face_passed"] is True
    assert ev["visible_fraction"] == pytest.approx(1.0)
    assert ev["beyond_passed"] is False
    assert ev["beyond_total"] == 2
    assert ev["beyond_hidden"] == 1
    assert ev["beyond_leaked"] == 1
    leaked_pts = [item["point"] for item in ev["beyond_results"] if not item["hidden"]]
    assert leaked_pts == [[5.0, 1.5]]


def test_visibility_probe_respects_portal_state():
    # A closed doorway at y=3.0 blocks the face behind it; open portals reveal it.
    walls = [[(2.0, 3.0), (4.0, 3.0)], [(6.0, 3.0), (8.0, 3.0)], [(2.0, 2.0), (8.0, 2.0)]]
    portals = [{"bounds": [(4.0, 3.0), (6.0, 3.0)], "closed": True}]

    closed_probe = _visibility_probe(
        id="vp-closed",
        faces=[{"from": [4.2, 2.2], "to": [5.8, 2.8]}],
        portals="closed",
    )
    open_probe = _visibility_probe(
        id="vp-open",
        faces=[{"from": [4.2, 2.2], "to": [5.8, 2.8]}],
        portals="open",
    )
    probes = validate_probes(
        {"version": PROBE_VERSION, "probes": [closed_probe, open_probe]}
    ).for_case("05-bone-crypt")

    closed_res, open_res = evaluate_probes(probes, structural_walls=walls, portals=portals)
    assert closed_res["passed"] is False
    assert closed_res["evidence"]["visible_fraction"] == pytest.approx(0.0)
    assert open_res["passed"] is True
    assert open_res["evidence"]["visible_fraction"] == pytest.approx(1.0)


def test_compare_reports_includes_measured_visibility_results_and_verdicts():
    from scripts.benchmark.compare import compare_reports, format_comparison

    probes = validate_probes({"version": PROBE_VERSION, "probes": [_visibility_probe()]}).for_case(
        "05-bone-crypt"
    )
    passing = evaluate_probes(probes, structural_walls=[[(2.0, 2.0), (8.0, 2.0)]], portals=[])[0]
    hidden = evaluate_probes(probes, structural_walls=[[(2.0, 3.0), (8.0, 3.0)]], portals=[])[0]

    ref = _sample_report({"floor-boundary": [passing], "paired-edges": [passing]})
    cand = _sample_report({"floor-boundary": [hidden], "paired-edges": [passing]})

    comp = compare_reports(ref, cand)
    assert comp["status"] == "regression"
    assert comp["exit_code"] == 1
    fb_probe = comp["cases"][0]["strategies"]["floor-boundary"]["probes"][0]
    pe_probe = comp["cases"][0]["strategies"]["paired-edges"]["probes"][0]
    assert fb_probe["verdict"] == "regressed"
    assert fb_probe["old"]["evidence"]["visible_fraction"] == pytest.approx(1.0)
    assert fb_probe["new"]["evidence"]["visible_fraction"] == pytest.approx(0.0)
    assert pe_probe["verdict"] == "pass"
    assert pe_probe["new"]["evidence"]["visible_fraction"] == pytest.approx(1.0)

    text = format_comparison(comp)
    assert "vp-north-brick" in text
    assert "REGRESSION" in text
    assert "0.0%" in text
    assert "80.0%" in text
    # Passing strategy also shows measured visibility fraction in comparison text.
    assert "100.0% >= 80.0%" in text


def test_compare_surfaces_new_beyond_leak_when_visibility_face_already_hidden():
    from scripts.benchmark.compare import compare_reports, format_comparison

    probe_def = _visibility_probe(beyond=[[5.0, 1.5], [3.5, 1.5]])
    probes = validate_probes({"version": PROBE_VERSION, "probes": [probe_def]}).for_case(
        "05-bone-crypt"
    )
    # Reference: wall at base (y=3.0) hides face (face_passed=False), but beyond points are hidden.
    hidden_only = evaluate_probes(probes, structural_walls=[[(2.0, 3.0), (8.0, 3.0)]], portals=[])[
        0
    ]
    # Candidate: base wall has a small gap at x=5.0 -> face still fails (<0.8), AND beyond[0] leaks!
    hidden_and_leaked = evaluate_probes(
        probes,
        structural_walls=[[(2.0, 3.0), (4.85, 3.0)], [(5.15, 3.0), (8.0, 3.0)]],
        portals=[],
    )[0]
    assert hidden_only["passed"] is False
    assert hidden_only["evidence"]["beyond_passed"] is True
    assert hidden_and_leaked["passed"] is False
    assert hidden_and_leaked["evidence"]["beyond_passed"] is False

    ref = _sample_report({"floor-boundary": [hidden_only], "paired-edges": [hidden_only]})
    cand = _sample_report({"floor-boundary": [hidden_and_leaked], "paired-edges": [hidden_only]})

    comp = compare_reports(ref, cand)
    assert comp["status"] == "regression"
    assert comp["exit_code"] == 1
    fb_probe = comp["cases"][0]["strategies"]["floor-boundary"]["probes"][0]
    assert fb_probe["verdict"] == "regressed"
    assert fb_probe["new_failures"]
    pe_probe = comp["cases"][0]["strategies"]["paired-edges"]["probes"][0]
    assert pe_probe["verdict"] == "existing_failure"

    text = format_comparison(comp)
    assert "REGRESSION" in text


def test_compare_surfaces_additional_beyond_point_leak_on_already_leaking_probe():
    from scripts.benchmark.compare import compare_reports

    probe_def = _visibility_probe(beyond=[[5.0, 1.5], [3.5, 1.5]])
    probes = validate_probes({"version": PROBE_VERSION, "probes": [probe_def]}).for_case(
        "05-bone-crypt"
    )
    # Reference: only beyond[0] at x=5.0 leaks.
    one_leak = evaluate_probes(
        probes,
        structural_walls=[[(2.0, 2.0), (4.85, 2.0)], [(5.15, 2.0), (8.0, 2.0)]],
        portals=[],
    )[0]
    # Candidate: both beyond[0] (x=5.0) and beyond[1] (ray crosses y=2.0 at x=3.714) leak.
    two_leaks = evaluate_probes(
        probes,
        structural_walls=[
            [(2.0, 2.0), (3.55, 2.0)],
            [(3.85, 2.0), (4.85, 2.0)],
            [(5.15, 2.0), (8.0, 2.0)],
        ],
        portals=[],
    )[0]
    assert one_leak["evidence"]["beyond_leaked"] == 1
    assert two_leaks["evidence"]["beyond_leaked"] == 2

    ref = _sample_report({"floor-boundary": [one_leak], "paired-edges": [one_leak]})
    cand = _sample_report({"floor-boundary": [two_leaks], "paired-edges": [one_leak]})

    comp = compare_reports(ref, cand)
    assert comp["status"] == "regression"
    assert comp["exit_code"] == 1
    fb_probe = comp["cases"][0]["strategies"]["floor-boundary"]["probes"][0]
    assert fb_probe["verdict"] == "regressed"
    assert any("beyond" in msg for msg in fb_probe["new_failures"])


def test_render_fog_preview_masks_hidden_regions_and_marks_failed_samples():
    import numpy as np

    from scripts.benchmark.render import LEGEND_HEIGHT, OVERLAY_COLORS, render_fog_preview

    ppg = 40.0
    rgb = np.full((10 * int(ppg), 10 * int(ppg), 3), (180, 175, 165), dtype=np.uint8)
    # Paint a distinct brick band in y in [2.0, 3.0], x in [3.0, 7.0]
    rgb[int(2 * ppg) : int(3 * ppg), int(3 * ppg) : int(7 * ppg)] = (170, 95, 65)

    vp = validate_probes({"version": PROBE_VERSION, "probes": [_visibility_probe()]}).probes[0]
    assert vp.kind == "visibility"

    # 1) Wall at base (y=3.0): face is masked (darkened), red defect markers drawn.
    base_walls = [[(2.0, 3.0), (8.0, 3.0)]]
    base_res = evaluate_probes([vp], structural_walls=base_walls, portals=[])[0]
    img_base = render_fog_preview(
        rgb,
        ppg=ppg,
        map_size=(10.0, 10.0),
        caption="05-bone-crypt | answer key",
        probe=vp,
        probe_result=base_res,
        structural_walls=base_walls,
        portals=[],
    )
    assert img_base.size == (rgb.shape[1], rgb.shape[0] + LEGEND_HEIGHT)
    arr_base = np.asarray(img_base)[: rgb.shape[0]]
    # Interior floor point (3.5, 5.5) is visible -> matches original bright RGB.
    assert tuple(arr_base[int(5.5 * ppg), int(3.5 * ppg)]) == (180, 175, 165)
    # Point behind the base wall (2.5, 2.5) is outside the visible region -> masked (darkened).
    behind_px_base = arr_base[int(2.5 * ppg), int(2.5 * ppg)]
    assert int(behind_px_base[0]) < 80
    # Failed sample / sight-line defect color is present on the map area.
    defect = np.array(OVERLAY_COLORS["defect"], dtype=np.uint8)
    assert np.all(arr_base == defect, axis=-1).any()

    # 2) Wall at far edge (y=2.0): face is visible (original brick color), beyond (5.0, 1.0) masked,
    #    and no defect markers on the map area.
    far_walls = [[(2.0, 2.0), (8.0, 2.0)]]
    far_res = evaluate_probes([vp], structural_walls=far_walls, portals=[])[0]
    img_far = render_fog_preview(
        rgb,
        ppg=ppg,
        map_size=(10.0, 10.0),
        caption="05-bone-crypt | floor-boundary",
        probe=vp,
        probe_result=far_res,
        structural_walls=far_walls,
        portals=[],
    )
    assert img_far.size == img_base.size
    arr_far = np.asarray(img_far)[: rgb.shape[0]]
    # Painted face point (4.0, 2.5) is unmasked -> original brick RGB.
    assert tuple(arr_far[int(2.5 * ppg), int(4.0 * ppg)]) == (170, 95, 65)
    # Beyond-wall point (5.0, 1.0) is masked -> darkened.
    assert int(arr_far[int(1.0 * ppg), int(5.0 * ppg), 0]) < 80
    # No red defect markers on a passing preview.
    assert not np.all(arr_far == defect, axis=-1).any()

    # 3) Gapped far-edge wall: visibility leaks beyond wall and defect sight line is marked.
    gap_walls = [[(2.0, 2.0), (4.85, 2.0)], [(5.15, 2.0), (8.0, 2.0)]]
    gap_res = evaluate_probes([vp], structural_walls=gap_walls, portals=[])[0]
    img_gap = render_fog_preview(
        rgb,
        ppg=ppg,
        map_size=(10.0, 10.0),
        caption="05-bone-crypt | paired-edges",
        probe=vp,
        probe_result=gap_res,
        structural_walls=gap_walls,
        portals=[],
    )
    arr_gap = np.asarray(img_gap)[: rgb.shape[0]]
    # Beyond-wall point (5.0, 1.2) directly through the gap is unmasked (or marked with defect).
    assert np.all(arr_gap == defect, axis=-1).any()


def _setup_synthetic_case(root: Path):
    import numpy as np
    from PIL import Image

    from scripts.benchmark.runner import CASES

    case = CASES[4]  # 05-bone-crypt
    (root / case.image).parent.mkdir(parents=True, exist_ok=True)
    ppg = 40
    pixels = np.full((10 * ppg, 10 * ppg, 3), 25, np.uint8)
    pixels[3 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (195, 185, 165)
    pixels[2 * ppg : 3 * ppg, 2 * ppg : 8 * ppg] = (170, 95, 65)  # painted brick band
    Image.fromarray(pixels).save(root / case.image)

    square = [(2.0, 3.0), (8.0, 3.0), (8.0, 8.0), (2.0, 8.0), (2.0, 3.0)]
    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [[{"x": x, "y": y} for x, y in square]],
        "objects_line_of_sight": [],
        "portals": [],
        "lights": [],
    }
    (root / case.key).write_text(json.dumps(key), encoding="utf8")
    return case


def test_cli_fog_requires_render_and_exits_2_with_clean_stdout(tmp_path: Path, capsys):
    from scripts.benchmark.runner import main

    _setup_synthetic_case(tmp_path)
    with pytest.raises(SystemExit) as exc:
        main(["--benchmark", str(tmp_path), "--case", "05", "--fog", "--json"])
    assert exc.value.code == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "--fog requires --render" in err


def test_cli_fog_saves_matched_aligned_views_and_reports_visibility_in_json_and_text(
    tmp_path: Path, capsys
):
    from PIL import Image

    from scripts.benchmark.render import FOG_SIMULATION_DISCLAIMER
    from scripts.benchmark.runner import load_report, main

    case = _setup_synthetic_case(tmp_path)
    probes_file = tmp_path / "probes.json"
    probes_file.write_text(
        json.dumps(
            {
                "version": PROBE_VERSION,
                "probes": [_visibility_probe(case=case.id)],
            }
        ),
        encoding="utf8",
    )

    render_dir = tmp_path / "ref_fog"
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--probes",
            str(probes_file),
            "--render",
            str(render_dir),
            "--fog",
        ]
    )
    out, _ = capsys.readouterr()
    assert "vp-north-brick" in out
    assert FOG_SIMULATION_DISCLAIMER in out

    report = load_report(render_dir)
    case_entry = report["cases"][0]
    fog_artifacts = case_entry["artifacts"]["fog"]
    assert fog_artifacts["status"] == "rendered"
    assert fog_artifacts["label"] == FOG_SIMULATION_DISCLAIMER
    vp_art = fog_artifacts["viewpoints"]["vp-north-brick"]
    assert vp_art["portals"] == "closed"

    input_size = Image.open(render_dir / case_entry["artifacts"]["input"]).size
    for view_key in ("key", "floor-boundary", "paired-edges"):
        img_path = render_dir / vp_art[view_key]
        assert img_path.is_file()
        assert Image.open(img_path).size == input_size


def test_cli_fog_reports_missing_viewpoints_without_polluting_json_stdout(tmp_path: Path, capsys):
    from scripts.benchmark.runner import load_report, main

    case = _setup_synthetic_case(tmp_path)
    empty_probes = tmp_path / "empty_probes.json"
    empty_probes.write_text(json.dumps({"version": PROBE_VERSION, "probes": []}), encoding="utf8")

    render_dir = tmp_path / "missing_vp"
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--probes",
            str(empty_probes),
            "--render",
            str(render_dir),
            "--fog",
            "--json",
        ]
    )
    out, err = capsys.readouterr()
    parsed = json.loads(out)  # Stdout must remain pure valid JSON.
    assert len(parsed) == 1
    assert parsed[0]["fog"]["status"] == "missing_viewpoints"
    assert case.id in err
    assert "missing viewpoints" in err.lower()

    report = load_report(render_dir)
    assert report["cases"][0]["artifacts"]["fog"]["status"] == "missing_viewpoints"


def test_cli_compare_with_fog_saves_candidate_previews_and_rejects_missing_render(
    tmp_path: Path, capsys
):
    from scripts.benchmark.runner import main

    case = _setup_synthetic_case(tmp_path)
    probes_file = tmp_path / "probes.json"
    probes_file.write_text(
        json.dumps({"version": PROBE_VERSION, "probes": [_visibility_probe(case=case.id)]}),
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
        ]
    )
    capsys.readouterr()

    # Invalid flag combination: --compare with --fog but no --render -> exit 2, empty stdout.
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
                "--fog",
                "--json",
            ]
        )
    assert exc.value.code == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "--fog requires --render" in err

    # Valid --compare --render --fog --json produces pure JSON with fog artifacts and verdicts.
    cand_dir = tmp_path / "cand"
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
            "--render",
            str(cand_dir),
            "--fog",
            "--json",
        ]
    )
    out, _ = capsys.readouterr()
    comp = json.loads(out)
    assert comp["status"] == "pass"
    assert comp["fog"][case.id]["status"] == "rendered"
    vp_art = comp["fog"][case.id]["viewpoints"]["vp-north-brick"]
    for view_key in ("key", "floor-boundary", "paired-edges"):
        assert (cand_dir / vp_art[view_key]).is_file()
