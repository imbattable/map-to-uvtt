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


def _sight_probe(**overrides):
    probe = {
        "id": "sight-01",
        "case": "01-weeping-crypt",
        "kind": "sight",
        "from": [2.5, 2.5],
        "to": [7.5, 2.5],
        "expected": "blocked",
        "portals": "closed",
    }
    probe.update(overrides)
    return probe


def test_load_probes_parses_valid_sight_probe_file(tmp_path: Path):
    path = tmp_path / "probes.json"
    payload = {
        "version": PROBE_VERSION,
        "probes": [
            _sight_probe(note="Connector wall must block sight"),
            _sight_probe(
                id="sight-02",
                case="05-bone-crypt",
                expected="clear",
                portals="open",
            ),
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf8")

    loaded = load_probes(path)
    assert loaded.version == PROBE_VERSION
    assert len(loaded.probes) == 2
    first = loaded.probes[0]
    assert first.id == "sight-01"
    assert first.case == "01-weeping-crypt"
    assert first.kind == "sight"
    assert first.start == (2.5, 2.5)
    assert first.end == (7.5, 2.5)
    assert first.expected == "blocked"
    assert first.portals == "closed"
    assert first.note == "Connector wall must block sight"


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({"version": 999, "probes": []}, "version"),
        ({"probes": []}, "version"),
        ({"version": PROBE_VERSION, "probes": "not-a-list"}, "probes"),
        ({"version": PROBE_VERSION, "probes": [_sight_probe(id="")]}, "id"),
        (
            {"version": PROBE_VERSION, "probes": [_sight_probe(), _sight_probe()]},
            "(?i)duplicate",
        ),
        ({"version": PROBE_VERSION, "probes": [_sight_probe(case="")]}, "case"),
        ({"version": PROBE_VERSION, "probes": [_sight_probe(kind="unknown")]}, "kind"),
        ({"version": PROBE_VERSION, "probes": [_sight_probe(expected="maybe")]}, "expected"),
        ({"version": PROBE_VERSION, "probes": [_sight_probe(portals="half")]}, "portals"),
        (
            {"version": PROBE_VERSION, "probes": [_sight_probe(**{"from": [1, 1], "to": [1, 1]})]},
            "zero-length",
        ),
        (
            {"version": PROBE_VERSION, "probes": [_sight_probe(**{"from": [True, 1]})]},
            "coordinate",
        ),
    ],
)
def test_validate_probes_rejects_invalid_definitions(payload, match):
    with pytest.raises(ProbeError, match=match):
        validate_probes(payload)


def test_sight_probe_detects_sub_tolerance_leak_even_when_f1_rounds_to_one():
    # A 100-grid wall with a 0.25-grid gap (< WALL_TOL=0.3) rounds to F1 1.000.
    key_walls = [[(0.0, 2.0), (100.0, 2.0)]]
    draft_walls = [[(0.0, 2.0), (49.875, 2.0)], [(50.125, 2.0), (100.0, 2.0)]]
    assert round(score_walls(draft_walls, key_walls, [], tol=WALL_TOL)["f1"], 3) == 1.000

    probes = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _sight_probe(
                    id="gap-leak",
                    case="room",
                    **{"from": [50.0, 1.0], "to": [50.0, 3.0]},
                    expected="blocked",
                    portals="closed",
                )
            ],
        }
    ).for_case("room")

    (result,) = evaluate_probes(probes, structural_walls=draft_walls, portals=[])
    assert result["id"] == "gap-leak"
    assert result["passed"] is False
    assert result["actual"] == "clear"
    assert result["evidence"]["gap_width"] == pytest.approx(0.25)
    assert result["evidence"]["nearest_blocker_distance"] == pytest.approx(0.125)
    assert result["evidence"]["gap_endpoints"] == [[49.875, 2.0], [50.125, 2.0]]


def test_sight_probe_flags_obstructed_clear_line_with_intersection_point():
    walls = [[(0.0, 2.0), (10.0, 2.0)]]
    probes = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _sight_probe(
                    id="hall-clear",
                    case="room",
                    **{"from": [5.0, 1.0], "to": [5.0, 3.0]},
                    expected="clear",
                    portals="closed",
                )
            ],
        }
    ).for_case("room")

    (result,) = evaluate_probes(probes, structural_walls=walls, portals=[])
    assert result["passed"] is False
    assert result["actual"] == "blocked"
    assert result["evidence"]["intersections"] == [[5.0, 2.0]]
    assert result["evidence"]["first_intersection"] == [5.0, 2.0]


def test_sight_probe_ignores_object_outlines():
    # Only structural walls and closed portals participate; object outlines are ignored.
    probes = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _sight_probe(
                    id="clear-past-pillar",
                    case="room",
                    **{"from": [1.0, 5.0], "to": [9.0, 5.0]},
                    expected="clear",
                    portals="closed",
                ),
                _sight_probe(
                    id="blocked-not-by-pillar",
                    case="room",
                    **{"from": [1.0, 5.0], "to": [9.0, 5.0]},
                    expected="blocked",
                    portals="closed",
                ),
            ],
        }
    ).for_case("room")

    results = evaluate_probes(probes, structural_walls=[], portals=[])
    assert results[0]["passed"] is True and results[0]["actual"] == "clear"
    assert results[1]["passed"] is False and results[1]["actual"] == "clear"


def test_sight_probe_respects_portal_states():
    closed_door = {"bounds": [(4.0, 2.0), (6.0, 2.0)], "closed": True}
    open_door = {"bounds": [(4.0, 6.0), (6.0, 6.0)], "closed": False}
    probes = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _sight_probe(
                    id="closed-blocks",
                    case="room",
                    **{"from": [5.0, 1.0], "to": [5.0, 3.0]},
                    expected="blocked",
                    portals="closed",
                ),
                _sight_probe(
                    id="open-lets-through",
                    case="room",
                    **{"from": [5.0, 1.0], "to": [5.0, 3.0]},
                    expected="clear",
                    portals="open",
                ),
                _sight_probe(
                    id="default-closed-blocks",
                    case="room",
                    **{"from": [5.0, 1.0], "to": [5.0, 3.0]},
                    expected="blocked",
                    portals="default",
                ),
                _sight_probe(
                    id="default-open-clear",
                    case="room",
                    **{"from": [5.0, 5.0], "to": [5.0, 7.0]},
                    expected="clear",
                    portals="default",
                ),
                _sight_probe(
                    id="closed-forces-open-door-shut",
                    case="room",
                    **{"from": [5.0, 5.0], "to": [5.0, 7.0]},
                    expected="blocked",
                    portals="closed",
                ),
            ],
        }
    ).for_case("room")

    results = evaluate_probes(probes, structural_walls=[], portals=[closed_door, open_door])
    assert [r["passed"] for r in results] == [True, True, True, True, True]


def _eval_one(probe_dict: dict, walls: list, portals: list | None = None) -> dict:
    probes = validate_probes({"version": PROBE_VERSION, "probes": [probe_dict]}).for_case(
        probe_dict["case"]
    )
    return evaluate_probes(probes, structural_walls=walls, portals=portals or [])[0]


def test_compare_flags_newly_failed_probe_separately_from_wall_metrics():
    from scripts.benchmark.compare import compare_reports, format_comparison

    probe = _sight_probe(
        id="north-wall",
        case="05-bone-crypt",
        **{"from": [5.0, 1.0], "to": [5.0, 3.0]},
        expected="blocked",
        portals="closed",
    )
    passing = _eval_one(probe, [[(0.0, 2.0), (10.0, 2.0)]])
    leaking = _eval_one(probe, [[(0.0, 2.0), (4.85, 2.0)], [(5.15, 2.0), (10.0, 2.0)]])

    ref = _sample_report({"floor-boundary": [passing], "paired-edges": [passing]})
    cand = _sample_report({"floor-boundary": [leaking], "paired-edges": [passing]})

    comp = compare_reports(ref, cand)
    assert comp["status"] == "regression"
    assert comp["exit_code"] == 1
    assert comp["summary"]["metrics_regressed"] == 0
    assert comp["summary"]["probes_regressed"] == 2  # floor-boundary and auto

    fb = comp["cases"][0]["strategies"]["floor-boundary"]
    assert fb["status"] == "regression"
    assert fb["probes_status"] == "regression"
    assert all(m["verdict"] == "unchanged" for m in fb["metrics"].values())
    assert fb["probes"][0]["id"] == "north-wall"
    assert fb["probes"][0]["verdict"] == "regressed"

    text = format_comparison(comp)
    assert "north-wall" in text
    assert "REGRESSION" in text
    assert "0.300 grid" in text


def test_compare_keeps_unchanged_known_failure_visible_on_passing_self_comparison():
    from scripts.benchmark.compare import compare_reports, format_comparison

    probe = _sight_probe(
        id="known-gap",
        case="05-bone-crypt",
        **{"from": [5.0, 1.0], "to": [5.0, 3.0]},
        expected="blocked",
        portals="closed",
    )
    leaking = _eval_one(probe, [[(0.0, 2.0), (4.85, 2.0)], [(5.15, 2.0), (10.0, 2.0)]])
    passing = _eval_one(probe, [[(0.0, 2.0), (10.0, 2.0)]])

    ref = _sample_report({"floor-boundary": [leaking], "paired-edges": [passing]})
    cand = _sample_report({"floor-boundary": [leaking], "paired-edges": [passing]})

    comp = compare_reports(ref, cand)
    assert comp["status"] == "pass"
    assert comp["exit_code"] == 0
    assert comp["summary"]["probes_regressed"] == 0
    assert comp["summary"]["probes_existing_failures"] == 2  # floor-boundary and auto

    fb = comp["cases"][0]["strategies"]["floor-boundary"]
    assert fb["probes_status"] == "pass"
    assert fb["probes_existing_failures"] == 1
    assert fb["probes"][0]["verdict"] == "existing_failure"

    text = format_comparison(comp)
    assert "Overall: PASS" in text
    assert "known-gap" in text
    assert "EXISTING FAILURE" in text
    assert "0.300 grid" in text


def test_compare_marks_fixed_probe_and_rejects_missing_or_mismatched_probes():
    from scripts.benchmark.compare import ComparisonError, compare_reports

    probe = _sight_probe(
        id="door-line",
        case="05-bone-crypt",
        **{"from": [5.0, 1.0], "to": [5.0, 3.0]},
        expected="blocked",
        portals="closed",
    )
    leaking = _eval_one(probe, [])
    passing = _eval_one(probe, [[(0.0, 2.0), (10.0, 2.0)]])

    # Fixed probe passes.
    ref = _sample_report({"floor-boundary": [leaking], "paired-edges": [passing]})
    cand = _sample_report({"floor-boundary": [passing], "paired-edges": [passing]})
    comp = compare_reports(ref, cand)
    assert comp["status"] == "pass"
    assert comp["cases"][0]["strategies"]["floor-boundary"]["probes"][0]["verdict"] == "fixed"
    assert comp["summary"]["probes_fixed"] == 2

    # Missing required probe in candidate -> ComparisonError.
    missing_cand = _sample_report({"floor-boundary": [], "paired-edges": [passing]})
    with pytest.raises(ComparisonError, match="door-line"):
        compare_reports(ref, missing_cand)

    # Extra probe in candidate missing from reference -> ComparisonError.
    empty_ref = _sample_report({"floor-boundary": [], "paired-edges": []})
    with pytest.raises(ComparisonError, match="door-line"):
        compare_reports(empty_ref, cand)

    # Mismatched probe definition (coordinates/expected changed) -> ComparisonError.
    altered_probe = dict(probe, expected="clear")
    altered = _eval_one(altered_probe, [])
    mismatched_cand = _sample_report({"floor-boundary": [altered], "paired-edges": [passing]})
    with pytest.raises(ComparisonError, match="door-line"):
        compare_reports(ref, mismatched_cand)


def _room_with_pillar_and_door(ppg: int = 40):
    import numpy as np

    pixels = np.full((10 * ppg, 10 * ppg, 3), 20, np.uint8)
    pixels[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (190, 180, 160)
    pixels[4 * ppg : int(5.6 * ppg), 4 * ppg : int(5.6 * ppg)] = 20  # object outline pillar
    pixels[76:85, 160:201] = (150, 90, 40)  # door at (4..5, 2)
    return pixels


def _setup_case(root: Path, *, pixels=None):
    from PIL import Image

    from scripts.benchmark.runner import CASES

    case = CASES[4]  # 05-bone-crypt
    (root / case.image).parent.mkdir(parents=True, exist_ok=True)
    img = _room_with_pillar_and_door() if pixels is None else pixels
    Image.fromarray(img).save(root / case.image)
    square = [(2.0, 2.0), (8.0, 2.0), (8.0, 8.0), (2.0, 8.0), (2.0, 2.0)]
    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [[{"x": x, "y": y} for x, y in square]],
        "objects_line_of_sight": [
            [
                {"x": 4, "y": 4},
                {"x": 5.6, "y": 4},
                {"x": 5.6, "y": 5.6},
                {"x": 4, "y": 5.6},
                {"x": 4, "y": 4},
            ]
        ],
        "portals": [{"bounds": [{"x": 4, "y": 2}, {"x": 5, "y": 2}], "closed": True}],
        "lights": [],
    }
    (root / case.key).write_text(json.dumps(key), encoding="utf8")
    return case


def test_cli_probes_render_marks_failed_lines_intersections_and_legend_on_aligned_overlays(
    tmp_path: Path, capsys
):
    import numpy as np
    from PIL import Image

    from scripts.benchmark.render import OVERLAY_COLORS
    from scripts.benchmark.runner import load_geometry, load_report, main

    case = _setup_case(tmp_path)
    probes_file = tmp_path / "reviewed_probes.json"
    probes_file.write_text(
        json.dumps(
            {
                "version": PROBE_VERSION,
                "probes": [
                    # Passes on floor-boundary (pillar outline ignored) and paired-edges.
                    _sight_probe(
                        id="clear-across-pillar",
                        case=case.id,
                        **{"from": [3.0, 4.8], "to": [7.0, 4.8]},
                        expected="clear",
                        portals="closed",
                    ),
                    # Fails on floor-boundary (west wall at x=2), passes on paired-edges.
                    _sight_probe(
                        id="obstructed-west",
                        case=case.id,
                        **{"from": [1.0, 6.5], "to": [3.5, 6.5]},
                        expected="clear",
                        portals="closed",
                    ),
                    # Passes on floor-boundary (wall blocks), fails on paired-edges (leak).
                    _sight_probe(
                        id="blocked-south",
                        case=case.id,
                        **{"from": [5.0, 7.0], "to": [5.0, 9.5]},
                        expected="blocked",
                        portals="closed",
                    ),
                ],
            }
        ),
        encoding="utf8",
    )

    out_dir = tmp_path / "ref"
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--probes",
            str(probes_file),
            "--render",
            str(out_dir),
            "--json",
        ]
    )
    cli_payload = json.loads(capsys.readouterr().out)
    assert len(cli_payload) == 1
    fb_probes = {p["id"]: p for p in cli_payload[0]["strategies"]["floor-boundary"]["probes"]}
    pe_probes = {p["id"]: p for p in cli_payload[0]["strategies"]["paired-edges"]["probes"]}
    assert fb_probes["clear-across-pillar"]["passed"] is True
    assert fb_probes["obstructed-west"]["passed"] is False
    assert fb_probes["blocked-south"]["passed"] is True
    assert pe_probes["blocked-south"]["passed"] is False

    # Saved report and geometry include probe results.
    report = load_report(out_dir)
    saved_fb = report["cases"][0]["strategies"]["floor-boundary"]["probes"]
    assert saved_fb == cli_payload[0]["strategies"]["floor-boundary"]["probes"]
    geom = load_geometry(out_dir / report["cases"][0]["artifacts"]["geometry"])
    assert len(geom["strategies"]["floor-boundary"]["probes"]) == 3
    assert len(geom["key"]["probes"]) == 3

    # All four overlays share the exact same extent and legend height.
    case_dir = out_dir / case.id
    names = ("input.png", "key.png", "floor-boundary.png", "paired-edges.png")
    images = {n: np.asarray(Image.open(case_dir / n).convert("RGB")) for n in names}
    assert len({img.shape for img in images.values()}) == 1

    # floor-boundary.png marks the failed obstructed-west line and its intersection point.
    fb_map = images["floor-boundary.png"][:400, :400]
    defect_rgb = np.asarray(OVERLAY_COLORS["defect"], dtype=np.uint8)
    marker_rgb = np.asarray(OVERLAY_COLORS["probe_marker"], dtype=np.uint8)
    assert np.any(np.all(fb_map == defect_rgb, axis=-1))
    assert np.any(np.all(fb_map == marker_rgb, axis=-1))

    # paired-edges.png marks the failed blocked-south sight leak line.
    pe_map = images["paired-edges.png"][:400, :400]
    assert np.any(np.all(pe_map == defect_rgb, axis=-1))

    # Legend bar includes distinct swatches for defect and probe_marker.
    legend = images["floor-boundary.png"][400:, :]
    assert np.any(np.all(legend == defect_rgb, axis=-1))
    assert np.any(np.all(legend == marker_rgb, axis=-1))


def test_cli_probes_compare_exit_codes_and_text_output(tmp_path: Path, capsys):
    from scripts.benchmark.runner import main

    case = _setup_case(tmp_path)
    probes_file = tmp_path / "probes.json"
    probes_file.write_text(
        json.dumps(
            {
                "version": PROBE_VERSION,
                "probes": [
                    _sight_probe(
                        id="known-defect",
                        case=case.id,
                        **{"from": [1.0, 6.5], "to": [3.5, 6.5]},
                        expected="clear",
                        portals="closed",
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
        ]
    )
    render_text = capsys.readouterr().out
    assert "gameplay probes" in render_text
    assert "known-defect" in render_text

    # Self-comparison passes (exit 0) while keeping existing failure visible.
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
    assert "known-defect" in comp_text
    assert "EXISTING FAILURE" in comp_text

    # Mutate reference so the probe was previously passing -> candidate fails -> exit 1.
    ref_report_path = ref_dir / "report.json"
    ref_data = json.loads(ref_report_path.read_text(encoding="utf8"))
    ref_data["cases"][0]["strategies"]["floor-boundary"]["probes"][0]["passed"] = True
    ref_data["cases"][0]["strategies"]["floor-boundary"]["probes"][0]["actual"] = "clear"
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
    reg_payload = json.loads(capsys.readouterr().out)
    assert reg_payload["status"] == "regression"
    assert reg_payload["summary"]["probes_regressed"] == 2

    # Invalid probe file exits 2 with empty stdout.
    bad_probes = tmp_path / "bad.json"
    bad_probes.write_text(json.dumps({"version": 99, "probes": []}), encoding="utf8")
    with pytest.raises(SystemExit) as exc_bad:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--probes",
                str(bad_probes),
                "--json",
            ]
        )
    assert exc_bad.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "version" in captured.err.lower()

    # Comparing with missing probe file (empty probes) against reference with probes -> exit 2.
    with pytest.raises(SystemExit) as exc_incompat:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--compare",
                str(ref_dir),
                "--json",
            ]
        )
    assert exc_incompat.value.code == 2
    captured2 = capsys.readouterr()
    assert captured2.out == ""
    assert "known-defect" in captured2.err


def test_default_probes_discovery_stays_separate_from_art(tmp_path: Path, monkeypatch):
    import scripts.benchmark.runner as bench

    # Simulate a repo-tracked probe file separate from the art directory.
    tracked_probes = tmp_path / "repo_probes" / "probes.json"
    tracked_probes.parent.mkdir(parents=True)
    tracked_probes.write_text(
        json.dumps(
            {
                "version": PROBE_VERSION,
                "probes": [
                    _sight_probe(
                        id="tracked-probe",
                        case="05-bone-crypt",
                        **{"from": [3.0, 5.0], "to": [7.0, 5.0]},
                        expected="clear",
                        portals="closed",
                    )
                ],
            }
        ),
        encoding="utf8",
    )
    monkeypatch.setattr(bench, "_DEFAULT_PROBES_PATH", tracked_probes)

    # Synthetic benchmark dir without manifest.md does NOT load repo probes implicitly.
    synth_bench = tmp_path / "synth_bench"
    synth_bench.mkdir()
    assert bench._resolve_probes(None, synth_bench).probes == ()

    # Real benchmark art dir (with manifest.md, e.g. from a worktree) discovers repo probes.
    art_bench = tmp_path / "main_checkout" / "benchmark"
    art_bench.mkdir(parents=True)
    (art_bench / "manifest.md").write_text("# Benchmark set\n", encoding="utf8")
    loaded = bench._resolve_probes(None, art_bench)
    assert [p.id for p in loaded.probes] == ["tracked-probe"]


def test_reviewed_core_probes_cover_all_five_battlemats_without_art():
    from scripts.benchmark.enclosure import EnclosureProbe
    from scripts.benchmark.portals import PortalProbe
    from scripts.benchmark.runner import _DEFAULT_PROBES_PATH, CASES
    from scripts.benchmark.visibility import VisibilityProbe

    assert _DEFAULT_PROBES_PATH.is_file(), f"Missing tracked probes file: {_DEFAULT_PROBES_PATH}"
    probe_set = load_probes(_DEFAULT_PROBES_PATH)
    assert probe_set.version == PROBE_VERSION

    known_case_ids = {case.id for case in CASES}
    core_case_ids = {case.id for case in CASES if case.group == "core"}
    assert {probe.case for probe in probe_set.probes} <= known_case_ids
    assert core_case_ids <= {probe.case for probe in probe_set.probes}

    # Every core battlemat has at least one visibility viewpoint for --fog previews.
    for case_id in core_case_ids:
        vis = [p for p in probe_set.for_case(case_id) if isinstance(p, VisibilityProbe)]
        assert vis, f"Expected at least one visibility viewpoint for {case_id}"

    # 01-weeping-crypt: enclosure, sight, and connector portal checks.
    p01 = probe_set.for_case("01-weeping-crypt")
    assert any(isinstance(p, EnclosureProbe) and p.expected == "sealed" for p in p01)
    assert any(isinstance(p, PortalProbe) for p in p01)

    # 04-lake-tower: interior divider enclosure/sight checks and all five portals.
    p04 = probe_set.for_case("04-lake-tower")
    assert any(isinstance(p, EnclosureProbe) and p.expected == "sealed" for p in p04)
    p04_portals = [p for p in p04 if isinstance(p, PortalProbe)]
    assert len(p04_portals) == 5

    # 05-bone-crypt: four open passages (reachable with portals closed) and nine painted brick runs.
    p05 = probe_set.for_case("05-bone-crypt")
    p05_passages = [
        p
        for p in p05
        if isinstance(p, EnclosureProbe) and p.expected == "reachable" and p.portals == "closed"
    ]
    assert len(p05_passages) == 4
    p05_faces = [face for p in p05 if isinstance(p, VisibilityProbe) for face in p.faces]
    assert len(p05_faces) == 9
    for p in p05:
        if isinstance(p, VisibilityProbe):
            assert p.beyond, f"Visibility probe {p.id} must also check points beyond the wall"
