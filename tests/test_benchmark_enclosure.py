import json
from pathlib import Path

import numpy as np
import pytest

from scripts.benchmark.probes import (
    PROBE_VERSION,
    ProbeError,
    evaluate_probes,
    load_probes,
    validate_probes,
)
from scripts.benchmark.render import OVERLAY_COLORS, render_overlay
from scripts.benchmark.runner import WALL_TOL, score_walls


def _enclosure_probe(**overrides):
    probe = {
        "id": "enc-01",
        "case": "01-weeping-crypt",
        "kind": "enclosure",
        "from": [5.0, 5.0],
        "to": [0.5, 0.5],
        "expected": "sealed",
        "portals": "closed",
    }
    probe.update(overrides)
    return probe


def test_load_probes_parses_valid_enclosure_probes(tmp_path: Path):
    path = tmp_path / "probes.json"
    payload = {
        "version": PROBE_VERSION,
        "probes": [
            _enclosure_probe(note="Central chamber must stay sealed"),
            _enclosure_probe(
                id="enc-02",
                case="05-bone-crypt",
                **{"from": [4.0, 5.0], "to": [8.0, 5.0]},
                expected="reachable",
                portals="closed",
            ),
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf8")

    loaded = load_probes(path)
    assert loaded.version == PROBE_VERSION
    assert len(loaded.probes) == 2
    first, second = loaded.probes
    assert first.id == "enc-01"
    assert first.case == "01-weeping-crypt"
    assert first.kind == "enclosure"
    assert first.start == (5.0, 5.0)
    assert first.end == (0.5, 0.5)
    assert first.expected == "sealed"
    assert first.portals == "closed"
    assert first.note == "Central chamber must stay sealed"
    assert second.kind == "enclosure"
    assert second.expected == "reachable"


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        (
            {"version": PROBE_VERSION, "probes": [_enclosure_probe(expected="blocked")]},
            "expected",
        ),
        (
            {"version": PROBE_VERSION, "probes": [_enclosure_probe(portals="ajar")]},
            "portals",
        ),
        (
            {
                "version": PROBE_VERSION,
                "probes": [_enclosure_probe(**{"from": [2.0, 2.0], "to": [2.0, 2.0]})],
            },
            "zero-length",
        ),
        (
            {"version": PROBE_VERSION, "probes": [_enclosure_probe(**{"to": [1.0, float("nan")]})]},
            "Non-finite",
        ),
    ],
)
def test_validate_probes_rejects_invalid_enclosure_definitions(payload, match):
    with pytest.raises(ProbeError, match=match):
        validate_probes(payload)


def _segments_intersect_strict(p, q, a, b) -> bool:
    """Independent segment-intersection check to verify witness paths never cross blockers."""
    eps = 1e-9
    rx, ry = q[0] - p[0], q[1] - p[1]
    sx, sy = b[0] - a[0], b[1] - a[1]
    rxs = rx * sy - ry * sx
    qpx, qpy = a[0] - p[0], a[1] - p[1]
    if abs(rxs) > eps:
        t = (qpx * sy - qpy * sx) / rxs
        u = (qpx * ry - qpy * rx) / rxs
        return -eps <= t <= 1.0 + eps and -eps <= u <= 1.0 + eps
    r_len_sq = rx * rx + ry * ry
    if r_len_sq <= eps:
        return False
    perp = abs(qpx * ry - qpy * rx) / (r_len_sq**0.5)
    if perp > eps:
        return False
    t0 = ((a[0] - p[0]) * rx + (a[1] - p[1]) * ry) / r_len_sq
    t1 = ((b[0] - p[0]) * rx + (b[1] - p[1]) * ry) / r_len_sq
    return max(0.0, min(t0, t1)) <= min(1.0, max(t0, t1)) + eps


def _assert_valid_witness_path(path, start, end, walls, portals):
    assert path is not None
    assert len(path) >= 2
    assert path[0] == pytest.approx(list(start))
    assert path[-1] == pytest.approx(list(end))
    blockers = []
    for line in walls:
        for a, b in zip(line, line[1:], strict=False):
            blockers.append((a, b))
    for portal in portals:
        if "bounds" in portal:
            blockers.append((portal["bounds"][0], portal["bounds"][1]))
        else:
            blockers.append((portal["a"], portal["b"]))
    for p, q in zip(path, path[1:], strict=False):
        for a, b in blockers:
            assert not _segments_intersect_strict(p, q, a, b), (
                f"Witness step {p}->{q} crossed blocker {a}->{b}"
            )


def test_sealed_room_passes_with_closed_portal_and_escapes_when_open():
    # 4x4 room [2,6]x[2,6] with doorway on east wall x=6 from y=3.5 to y=4.5.
    walls = [
        [(2.0, 2.0), (6.0, 2.0), (6.0, 3.5)],
        [(6.0, 4.5), (6.0, 6.0), (2.0, 6.0), (2.0, 2.0)],
    ]
    portals = [{"bounds": [(6.0, 3.5), (6.0, 4.5)], "closed": True}]

    probes = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _enclosure_probe(
                    id="sealed-closed",
                    case="room",
                    **{"from": [4.0, 4.0], "to": [8.0, 4.0]},
                    expected="sealed",
                    portals="closed",
                ),
                _enclosure_probe(
                    id="open-door-escape",
                    case="room",
                    **{"from": [4.0, 4.0], "to": [8.0, 4.0]},
                    expected="reachable",
                    portals="open",
                ),
            ],
        }
    ).for_case("room")

    closed_res, open_res = evaluate_probes(probes, structural_walls=walls, portals=portals)
    assert closed_res["passed"] is True
    assert closed_res["actual"] == "sealed"
    assert closed_res["evidence"]["witness_path"] is None

    assert open_res["passed"] is True
    assert open_res["actual"] == "reachable"
    _assert_valid_witness_path(
        open_res["evidence"]["witness_path"], (4.0, 4.0), (8.0, 4.0), walls, []
    )


@pytest.mark.parametrize(
    ("gap_label", "walls"),
    [
        (
            "horizontal-0.05",
            [
                [(2.0, 2.0), (3.975, 2.0)],
                [(4.025, 2.0), (6.0, 2.0), (6.0, 6.0), (2.0, 6.0), (2.0, 2.0)],
            ],
        ),
        (
            "vertical-0.01",
            [
                [(2.0, 2.0), (6.0, 2.0), (6.0, 2.495)],
                [(6.0, 2.505), (6.0, 6.0), (2.0, 6.0), (2.0, 2.0)],
            ],
        ),
        (
            "corner-0.02",
            [
                [(2.0, 2.0), (5.98, 2.0)],
                [(6.0, 2.02), (6.0, 6.0), (2.0, 6.0), (2.0, 2.0)],
            ],
        ),
    ],
)
def test_small_real_gap_fails_sealed_probe_with_valid_witness_path(gap_label, walls):
    key_walls = [[(2.0, 2.0), (6.0, 2.0), (6.0, 6.0), (2.0, 6.0), (2.0, 2.0)]]
    # Gap is well below WALL_TOL, so wall F1 rounds to 1.000.
    assert round(score_walls(walls, key_walls, [], tol=WALL_TOL)["f1"], 3) == 1.000

    probes = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _enclosure_probe(
                    id=f"leak-{gap_label}",
                    case="room",
                    **{"from": [4.0, 4.0], "to": [8.0, 4.0]},
                    expected="sealed",
                    portals="closed",
                )
            ],
        }
    ).for_case("room")

    (result,) = evaluate_probes(probes, structural_walls=walls, portals=[])
    assert result["passed"] is False
    assert result["actual"] == "reachable"
    assert "escape" in result["summary"].lower()
    _assert_valid_witness_path(
        result["evidence"]["witness_path"], (4.0, 4.0), (8.0, 4.0), walls, []
    )
    assert result["evidence"]["path_length"] > 4.0


def test_winding_u_corridor_open_vs_blocked_around_corner():
    # U-shaped corridor enclosed by outer box [1,9]x[1,7] and central divider x=5 from y=3 to y=7.
    # Start (3, 5) must go north around y=3, cross east, then go south to (7, 5).
    outer = [(1.0, 1.0), (9.0, 1.0), (9.0, 7.0), (1.0, 7.0), (1.0, 1.0)]
    divider = [(5.0, 3.0), (5.0, 7.0)]
    open_walls = [outer, divider]

    probe = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _enclosure_probe(
                    id="winding-route",
                    case="corridor",
                    **{"from": [3.0, 5.0], "to": [7.0, 5.0]},
                    expected="reachable",
                    portals="closed",
                )
            ],
        }
    ).for_case("corridor")

    (open_res,) = evaluate_probes(probe, structural_walls=open_walls, portals=[])
    assert open_res["passed"] is True
    assert open_res["actual"] == "reachable"
    _assert_valid_witness_path(
        open_res["evidence"]["witness_path"], (3.0, 5.0), (7.0, 5.0), open_walls, []
    )
    assert open_res["evidence"]["path_length"] > 4.0

    # Block the north connector of the U-corridor with a wall from (5, 1) to (5, 3).
    blocker_wall = [(5.0, 1.0), (5.0, 3.0)]
    blocked_walls = [outer, divider, blocker_wall]
    (blocked_res,) = evaluate_probes(probe, structural_walls=blocked_walls, portals=[])
    assert blocked_res["passed"] is False
    assert blocked_res["actual"] == "sealed"
    assert blocked_res["evidence"]["witness_path"] is None
    assert blocked_res["evidence"]["obstruction_kind"] == "structural_wall"
    assert blocked_res["evidence"]["obstruction_point"] is not None
    assert blocked_res["evidence"]["obstruction_point"][0] == pytest.approx(5.0)
    assert blocked_res["evidence"]["obstruction_distance"] == pytest.approx(
        (
            (blocked_res["evidence"]["obstruction_point"][0] - 3.0) ** 2
            + (blocked_res["evidence"]["obstruction_point"][1] - 5.0) ** 2
        )
        ** 0.5
    )


def test_open_passage_passes_without_portal_and_fails_with_false_closed_portal():
    # Two rooms [1,5]x[1,6] and [5,9]x[1,6] joined by an open passage on x=5, y in [3,4].
    walls = [
        [(1.0, 1.0), (9.0, 1.0), (9.0, 6.0), (1.0, 6.0), (1.0, 1.0)],
        [(5.0, 1.0), (5.0, 3.0)],
        [(5.0, 4.0), (5.0, 6.0)],
    ]
    probe = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _enclosure_probe(
                    id="open-passage",
                    case="crypt",
                    **{"from": [3.0, 3.5], "to": [7.0, 3.5]},
                    expected="reachable",
                    portals="closed",
                )
            ],
        }
    ).for_case("crypt")

    (open_res,) = evaluate_probes(probe, structural_walls=walls, portals=[])
    assert open_res["passed"] is True
    assert open_res["actual"] == "reachable"

    false_portal = [{"bounds": [(5.0, 3.0), (5.0, 4.0)], "closed": True}]
    (blocked_res,) = evaluate_probes(probe, structural_walls=walls, portals=false_portal)
    assert blocked_res["passed"] is False
    assert blocked_res["actual"] == "sealed"
    assert blocked_res["evidence"]["obstruction_kind"] == "portal"
    assert blocked_res["evidence"]["obstruction_segment"] == [[5.0, 3.0], [5.0, 4.0]]
    assert blocked_res["evidence"]["obstruction_point"] == pytest.approx([5.0, 3.5])
    assert blocked_res["evidence"]["obstruction_distance"] == pytest.approx(2.0)
    assert "portal" in blocked_res["summary"].lower()


def test_enclosure_probe_respects_default_portal_state():
    walls = [
        [(1.0, 1.0), (9.0, 1.0), (9.0, 6.0), (1.0, 6.0), (1.0, 1.0)],
        [(5.0, 1.0), (5.0, 3.0)],
        [(5.0, 4.0), (5.0, 6.0)],
    ]
    probe = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _enclosure_probe(
                    id="default-portal",
                    case="crypt",
                    **{"from": [3.0, 3.5], "to": [7.0, 3.5]},
                    expected="reachable",
                    portals="default",
                )
            ],
        }
    ).for_case("crypt")

    (open_default,) = evaluate_probes(
        probe,
        structural_walls=walls,
        portals=[{"bounds": [(5.0, 3.0), (5.0, 4.0)], "closed": False}],
    )
    assert open_default["passed"] is True

    (closed_default,) = evaluate_probes(
        probe,
        structural_walls=walls,
        portals=[{"bounds": [(5.0, 3.0), (5.0, 4.0)], "closed": True}],
    )
    assert closed_default["passed"] is False


def test_diagonal_room_sealed_vs_small_gap():
    sealed_diamond = [[(5.0, 2.0), (8.0, 5.0), (5.0, 8.0), (2.0, 5.0), (5.0, 2.0)]]
    gapped_diamond = [
        [(5.0, 2.0), (6.48, 3.48)],
        [(6.52, 3.52), (8.0, 5.0), (5.0, 8.0), (2.0, 5.0), (5.0, 2.0)],
    ]
    probe = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _enclosure_probe(
                    id="diamond-seal",
                    case="diag",
                    **{"from": [5.0, 5.0], "to": [9.0, 5.0]},
                    expected="sealed",
                    portals="closed",
                )
            ],
        }
    ).for_case("diag")

    (sealed_res,) = evaluate_probes(probe, structural_walls=sealed_diamond, portals=[])
    assert sealed_res["passed"] is True
    assert sealed_res["actual"] == "sealed"

    (leak_res,) = evaluate_probes(probe, structural_walls=gapped_diamond, portals=[])
    assert leak_res["passed"] is False
    assert leak_res["actual"] == "reachable"
    _assert_valid_witness_path(
        leak_res["evidence"]["witness_path"], (5.0, 5.0), (9.0, 5.0), gapped_diamond, []
    )


def test_render_overlay_draws_enclosure_witness_path_and_obstruction_evidence():
    rgb = np.full((400, 400, 3), 40, dtype=np.uint8)
    defect_rgb = np.asarray(OVERLAY_COLORS["defect"], dtype=np.uint8)
    marker_rgb = np.asarray(OVERLAY_COLORS["probe_marker"], dtype=np.uint8)

    # 1. Escape witness path (sealed probe failed) drawn in defect color.
    gapped_walls = [
        [(2.0, 2.0), (3.9, 2.0)],
        [(4.1, 2.0), (6.0, 2.0), (6.0, 6.0), (2.0, 6.0), (2.0, 2.0)],
    ]
    leak_probe = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _enclosure_probe(
                    id="escape-leak",
                    case="room",
                    **{"from": [4.0, 4.0], "to": [8.0, 4.0]},
                    expected="sealed",
                    portals="closed",
                )
            ],
        }
    ).for_case("room")
    leak_results = evaluate_probes(leak_probe, structural_walls=gapped_walls, portals=[])
    leak_img = np.asarray(
        render_overlay(
            rgb,
            ppg=40.0,
            caption="escape test",
            structural_walls=gapped_walls,
            probes=leak_results,
        )
    )[:400, :400]
    assert np.any(np.all(leak_img == defect_rgb, axis=-1))

    # 2. Blocked route (reachable probe failed by false portal) draws both defect and marker colors.
    passage_walls = [
        [(1.0, 1.0), (9.0, 1.0), (9.0, 6.0), (1.0, 6.0), (1.0, 1.0)],
        [(5.0, 1.0), (5.0, 3.0)],
        [(5.0, 4.0), (5.0, 6.0)],
    ]
    false_portal = [{"bounds": [(5.0, 3.0), (5.0, 4.0)], "closed": True}]
    blocked_probe = validate_probes(
        {
            "version": PROBE_VERSION,
            "probes": [
                _enclosure_probe(
                    id="blocked-passage",
                    case="room",
                    **{"from": [3.0, 3.5], "to": [7.0, 3.5]},
                    expected="reachable",
                    portals="closed",
                )
            ],
        }
    ).for_case("room")
    blocked_results = evaluate_probes(
        blocked_probe, structural_walls=passage_walls, portals=false_portal
    )
    blocked_img = np.asarray(
        render_overlay(
            rgb,
            ppg=40.0,
            caption="blocked test",
            structural_walls=passage_walls,
            portals=false_portal,
            probes=blocked_results,
        )
    )[:400, :400]
    assert np.any(np.all(blocked_img == defect_rgb, axis=-1))
    assert np.any(np.all(blocked_img == marker_rgb, axis=-1))

    # 3. Passing enclosure probe draws no defect or marker pixels.
    open_results = evaluate_probes(blocked_probe, structural_walls=passage_walls, portals=[])
    pass_img = np.asarray(
        render_overlay(
            rgb,
            ppg=40.0,
            caption="pass test",
            structural_walls=passage_walls,
            probes=open_results,
        )
    )[:400, :400]
    assert not np.any(np.all(pass_img == defect_rgb, axis=-1))
    assert not np.any(np.all(pass_img == marker_rgb, axis=-1))


def _setup_room_case(root: Path):
    from PIL import Image

    from scripts.benchmark.runner import CASES

    ppg = 40
    pixels = np.full((10 * ppg, 10 * ppg, 3), 20, np.uint8)
    pixels[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (190, 180, 160)
    # Free-standing pillar (object outline, must NOT block enclosure probes).
    pixels[4 * ppg : int(5.6 * ppg), 4 * ppg : int(5.6 * ppg)] = 20
    pixels[76:85, 160:201] = (150, 90, 40)  # door at (4..5, 2)

    case = CASES[4]  # 05-bone-crypt
    (root / case.image).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels).save(root / case.image)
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


def test_cli_enclosure_probes_render_compare_and_regression_exit_codes(tmp_path: Path, capsys):
    from PIL import Image

    from scripts.benchmark.runner import load_geometry, load_report, main

    case = _setup_room_case(tmp_path)
    probes_file = tmp_path / "enclosure_probes.json"
    probes_file.write_text(
        json.dumps(
            {
                "version": PROBE_VERSION,
                "probes": [
                    # Object outline around pillar (4..5.6, 4..5.6) is ignored -> reachable.
                    _enclosure_probe(
                        id="across-pillar",
                        case=case.id,
                        **{"from": [3.0, 4.8], "to": [4.8, 4.8]},
                        expected="reachable",
                        portals="closed",
                    ),
                    # Room interior to exterior: sealed on floor-boundary, leaks on paired-edges.
                    _enclosure_probe(
                        id="room-seal",
                        case=case.id,
                        **{"from": [3.0, 6.5], "to": [0.5, 6.5]},
                        expected="sealed",
                        portals="closed",
                    ),
                    # Intentionally expecting reachable across closed outer wall -> blocked on fb.
                    _enclosure_probe(
                        id="blocked-passage",
                        case=case.id,
                        **{"from": [3.0, 6.5], "to": [0.5, 6.5]},
                        expected="reachable",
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
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    fb_probes = {p["id"]: p for p in payload[0]["strategies"]["floor-boundary"]["probes"]}
    assert fb_probes["across-pillar"]["passed"] is True
    assert fb_probes["room-seal"]["passed"] is True
    assert fb_probes["blocked-passage"]["passed"] is False
    assert fb_probes["blocked-passage"]["evidence"]["obstruction_point"] is not None

    # Saved report and geometry preserve enclosure probes.
    report = load_report(ref_dir)
    assert (
        report["cases"][0]["strategies"]["floor-boundary"]["probes"]
        == (payload[0]["strategies"]["floor-boundary"]["probes"])
    )
    geom = load_geometry(ref_dir / report["cases"][0]["artifacts"]["geometry"])
    assert len(geom["strategies"]["floor-boundary"]["probes"]) == 3
    assert len(geom["key"]["probes"]) == 3

    # Overlay marks blocked-passage obstruction in defect & marker colors.
    fb_img = np.asarray(Image.open(ref_dir / case.id / "floor-boundary.png").convert("RGB"))[
        :400, :400
    ]
    defect_rgb = np.asarray(OVERLAY_COLORS["defect"], dtype=np.uint8)
    marker_rgb = np.asarray(OVERLAY_COLORS["probe_marker"], dtype=np.uint8)
    assert np.any(np.all(fb_img == defect_rgb, axis=-1))
    assert np.any(np.all(fb_img == marker_rgb, axis=-1))

    # Self-comparison passes (exit 0) while surfacing existing failure.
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
    assert "blocked-passage" in comp_text
    assert "EXISTING FAILURE" in comp_text

    # Mutate reference so blocked-passage was previously passing -> regression -> exit 1.
    ref_path = ref_dir / "report.json"
    ref_data = json.loads(ref_path.read_text(encoding="utf8"))
    for p in ref_data["cases"][0]["strategies"]["floor-boundary"]["probes"]:
        if p["id"] == "blocked-passage":
            p["passed"] = True
            p["actual"] = "reachable"
    ref_path.write_text(json.dumps(ref_data, indent=2), encoding="utf8")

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
    assert reg_payload["summary"]["probes_regressed"] >= 1
