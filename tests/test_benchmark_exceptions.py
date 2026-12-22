"""Tests for reviewed benchmark comparison exceptions."""

import copy
import json
from pathlib import Path

import pytest

from scripts.benchmark.compare import compare_reports, format_comparison
from scripts.benchmark.exceptions import load_exceptions, reference_report_fingerprint
from scripts.benchmark.runner import PROBE_VERSION, REPORT_VERSION, main


def _make_report(
    *,
    revision: str = "rev-ref",
    case_id: str = "05-bone-crypt",
    auto_strategy: str = "floor-boundary",
    fb_overrides: dict | None = None,
    pe_overrides: dict | None = None,
) -> dict:
    base_strategy = {
        "walls": {
            "precision": 1.0,
            "recall": 1.0,
            "f1": 1.0,
            "draft_count": 1,
            "draft_length": 10.0,
        },
        "structural_walls": {
            "precision": 1.0,
            "recall": 1.0,
            "f1": 1.0,
            "draft_count": 1,
            "draft_length": 10.0,
        },
        "object_outlines": {
            "precision": 0.0,
            "recall": 0.0,
            "f1": 0.0,
            "draft_count": 0,
            "draft_length": 0.0,
        },
        "portals": {"scored": True, "tp": 2, "fp": 0, "fn": 0},
        "max_dent": 0.0,
        "near_misses": 0,
    }
    fb = copy.deepcopy(base_strategy)
    pe = copy.deepcopy(base_strategy)
    for target, overrides in ((fb, fb_overrides or {}), (pe, pe_overrides or {})):
        for path, val in overrides.items():
            parts = path.split(".")
            cur = target
            for part in parts[:-1]:
                cur = cur[part]
            cur[parts[-1]] = val
    return {
        "version": REPORT_VERSION,
        "revision": revision,
        "scope": "focused",
        "selectors": ["05"],
        "case_ids": [case_id],
        "tolerances": {"wall": 0.3, "portal": 0.75, "light": 1.0},
        "probe_version": PROBE_VERSION,
        "cases": [
            {
                "id": case_id,
                "group": "core",
                "grid": {"top": 40, "runners_up": [], "answer_key": 40.0, "key_offered": True},
                "auto_strategy": auto_strategy,
                "strategies": {"floor-boundary": fb, "paired-edges": pe},
                "lights": {"scored": False, "fp": 0},
                "fingerprints": {"input_sha256": "a" * 64, "key_sha256": "b" * 64},
                "confirmed_grid": {
                    "pixels_per_grid": 40.0,
                    "map_size": {"x": 10, "y": 10},
                    "image_size": {"width": 400, "height": 400},
                },
            }
        ],
    }


def test_exception_bound_to_immutable_dirty_reference_report_content(tmp_path: Path):
    from scripts.benchmark.compare import ComparisonError

    # Two distinct dirty references on the exact same commit+dirty revision string.
    dirty_ref_1 = _make_report(revision="abc1234+dirty", fb_overrides={"structural_walls.f1": 0.90})
    dirty_ref_2 = _make_report(revision="abc1234+dirty", fb_overrides={"structural_walls.f1": 0.95})
    cand = _make_report(revision="def5678", fb_overrides={"structural_walls.f1": 0.85})

    fp_1 = reference_report_fingerprint(dirty_ref_1)
    fp_2 = reference_report_fingerprint(dirty_ref_2)
    assert fp_1 != fp_2

    exc_file = tmp_path / "dirty-exc.json"
    exc_file.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": "abc1234+dirty",
                        "reference_fingerprint": fp_1,
                        "case": "05-bone-crypt",
                        "strategy": "floor-boundary",
                        "metric": "structural_walls.f1",
                        "bound": 0.85,
                        "reason": "Approved against dirty_ref_1 only",
                    },
                    {
                        "reference": "abc1234+dirty",
                        "reference_fingerprint": fp_1,
                        "case": "05-bone-crypt",
                        "strategy": "auto",
                        "metric": "structural_walls.f1",
                        "bound": 0.85,
                        "reason": "Approved against dirty_ref_1 only",
                    },
                ],
            }
        ),
        encoding="utf8",
    )
    loaded = load_exceptions(exc_file)

    ok = compare_reports(dirty_ref_1, cand, exceptions=loaded)
    assert ok["status"] == "pass"
    assert ok["reference"]["fingerprint"] == fp_1

    # Same revision string ("abc1234+dirty") but different report content -> must be rejected!
    with pytest.raises(ComparisonError, match="reference_fingerprint"):
        compare_reports(dirty_ref_2, cand, exceptions=loaded)


def test_exact_bound_exception_accepts_regression_and_reports_separately(tmp_path: Path):
    ref = _make_report(revision="rev-ref")
    ref_fp = reference_report_fingerprint(ref)
    cand = _make_report(
        revision="rev-cand",
        fb_overrides={"structural_walls.recall": 0.749},
    )

    exc_file = tmp_path / "exceptions.json"
    exc_file.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "floor-boundary",
                        "metric": "structural_walls.recall",
                        "bound": 0.749,
                        "reason": "Reveal upright painted brickwork",
                    },
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "auto",
                        "metric": "structural_walls.recall",
                        "bound": 0.749,
                        "reason": "Reveal upright painted brickwork",
                    },
                ],
            }
        ),
        encoding="utf8",
    )

    exceptions = load_exceptions(exc_file)
    result = compare_reports(
        ref,
        cand,
        exceptions=exceptions,
        exceptions_path=str(exc_file),
    )

    assert result["status"] == "pass"
    assert result["exit_code"] == 0
    assert result["summary"]["metrics_regressed"] == 0
    assert result["summary"]["metrics_accepted"] == 2
    assert result["summary"]["metrics_unchanged"] == 31

    fb_metric = result["cases"][0]["strategies"]["floor-boundary"]["metrics"][
        "structural_walls.recall"
    ]
    assert fb_metric["old"] == 1.0
    assert fb_metric["new"] == 0.749
    assert fb_metric["delta"] == pytest.approx(-0.251)
    assert fb_metric["verdict"] == "accepted"
    assert fb_metric["exception"]["bound"] == 0.749
    assert fb_metric["exception"]["reason"] == "Reveal upright painted brickwork"
    assert fb_metric["exception"]["within_bound"] is True

    assert result["exceptions"]["path"] == str(exc_file)
    assert len(result["exceptions"]["applied"]) == 2
    assert result["exceptions"]["applied"][0]["case"] == "05-bone-crypt"
    assert result["exceptions"]["applied"][0]["reason"] == "Reveal upright painted brickwork"

    text = format_comparison(result)
    assert "Accepted exceptions" in text
    assert "ACCEPTED" in text
    assert "Reveal upright painted brickwork" in text
    assert "2 accepted" in text


def test_unrounded_bound_rejects_value_just_outside_bound(tmp_path: Path):
    ref = _make_report(revision="rev-ref")
    ref_fp = reference_report_fingerprint(ref)
    # 0.7489 rounds to 0.749 at 3 decimals, but is strictly below bound 0.749.
    cand = _make_report(
        revision="rev-cand",
        fb_overrides={"structural_walls.recall": 0.7489},
    )

    exc_file = tmp_path / "exceptions.json"
    exc_file.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "floor-boundary",
                        "metric": "structural_walls.recall",
                        "bound": 0.749,
                        "reason": "Reveal upright painted brickwork",
                    },
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "auto",
                        "metric": "structural_walls.recall",
                        "bound": 0.749,
                        "reason": "Reveal upright painted brickwork",
                    },
                ],
            }
        ),
        encoding="utf8",
    )

    result = compare_reports(ref, cand, exceptions=load_exceptions(exc_file))
    assert result["status"] == "regression"
    assert result["exit_code"] == 1
    assert result["summary"]["metrics_regressed"] == 2
    assert result["summary"]["metrics_accepted"] == 0
    assert result["exceptions"]["applied"] == []

    fb_metric = result["cases"][0]["strategies"]["floor-boundary"]["metrics"][
        "structural_walls.recall"
    ]
    assert fb_metric["verdict"] == "regressed"
    assert fb_metric["exception"]["within_bound"] is False

    text = format_comparison(result)
    assert "0.7489" in text
    assert "0.7490" in text
    assert "exceeded bound >= 0.7490" in text


def test_lower_is_better_metrics_exact_and_exceeded_bounds(tmp_path: Path):
    ref = _make_report(revision="rev-ref")
    ref_fp = reference_report_fingerprint(ref)
    cand_exact = _make_report(
        revision="rev-cand",
        pe_overrides={"max_dent": 0.1, "near_misses": 2},
    )
    exc_file = tmp_path / "exceptions.json"
    exc_file.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "paired-edges",
                        "metric": "max_dent",
                        "bound": 0.1,
                        "reason": "Acceptable slight dent at corner",
                    },
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "paired-edges",
                        "metric": "near_misses",
                        "bound": 2,
                        "reason": "Reviewed two small near-misses",
                    },
                ],
            }
        ),
        encoding="utf8",
    )
    exceptions = load_exceptions(exc_file)

    ok = compare_reports(ref, cand_exact, exceptions=exceptions)
    assert ok["status"] == "pass"
    assert ok["exit_code"] == 0
    assert ok["summary"]["metrics_accepted"] == 2
    pe = ok["cases"][0]["strategies"]["paired-edges"]["metrics"]
    assert pe["max_dent"]["verdict"] == "accepted"
    assert pe["near_misses"]["verdict"] == "accepted"
    assert "<= 0.100" in format_comparison(ok)

    # Just above max_dent bound (rounds to 0.100 at 3 decimals) must fail.
    cand_over = _make_report(
        revision="rev-cand",
        pe_overrides={"max_dent": 0.1001, "near_misses": 2},
    )
    bad = compare_reports(ref, cand_over, exceptions=exceptions)
    assert bad["status"] == "regression"
    assert bad["exit_code"] == 1
    assert bad["summary"]["metrics_regressed"] == 1
    assert bad["summary"]["metrics_accepted"] == 1
    assert bad["cases"][0]["strategies"]["paired-edges"]["metrics"]["max_dent"]["verdict"] == (
        "regressed"
    )
    assert bad["cases"][0]["strategies"]["paired-edges"]["metrics"]["near_misses"]["verdict"] == (
        "accepted"
    )
    assert "exceeded bound <= 0.1000" in format_comparison(bad)


def test_wrong_strategy_scope_and_simultaneous_second_regression_still_fail(tmp_path: Path):
    ref = _make_report(revision="rev-ref")
    ref_fp = reference_report_fingerprint(ref)
    # Regression on floor-boundary structural recall AND a simultaneous portal regression.
    cand = _make_report(
        revision="rev-cand",
        fb_overrides={"structural_walls.recall": 0.75, "portals.fn": 1},
    )

    # 1. Wrong strategy scope: exception only covers paired-edges, not floor-boundary/auto.
    wrong_strat = tmp_path / "wrong-strat.json"
    wrong_strat.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "paired-edges",
                        "metric": "structural_walls.recall",
                        "bound": 0.75,
                        "reason": "Wrong strategy",
                    }
                ],
            }
        ),
        encoding="utf8",
    )
    res_wrong = compare_reports(ref, cand, exceptions=load_exceptions(wrong_strat))
    assert res_wrong["status"] == "regression"
    assert res_wrong["exit_code"] == 1
    assert res_wrong["summary"]["metrics_accepted"] == 0
    assert (
        res_wrong["cases"][0]["strategies"]["floor-boundary"]["metrics"]["structural_walls.recall"][
            "verdict"
        ]
        == "regressed"
    )

    # 2. Wall-score exception accepts wall recall, but CANNOT suppress simultaneous portal failure.
    wall_only = tmp_path / "wall-only.json"
    wall_only.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "floor-boundary",
                        "metric": "structural_walls.recall",
                        "bound": 0.75,
                        "reason": "Reveal upright painted brickwork",
                    },
                    {
                        "reference": "rev-ref",
                        "reference_fingerprint": ref_fp,
                        "case": "05-bone-crypt",
                        "strategy": "auto",
                        "metric": "structural_walls.recall",
                        "bound": 0.75,
                        "reason": "Reveal upright painted brickwork",
                    },
                ],
            }
        ),
        encoding="utf8",
    )
    res_simul = compare_reports(ref, cand, exceptions=load_exceptions(wall_only))
    assert res_simul["status"] == "regression"
    assert res_simul["exit_code"] == 1
    assert res_simul["summary"]["metrics_accepted"] == 2
    assert res_simul["summary"]["metrics_regressed"] == 2
    fb_metrics = res_simul["cases"][0]["strategies"]["floor-boundary"]["metrics"]
    assert fb_metrics["structural_walls.recall"]["verdict"] == "accepted"
    assert fb_metrics["portals.fn"]["verdict"] == "regressed"

    text = format_comparison(res_simul)
    assert "Overall: REGRESSION" in text
    assert "Accepted exceptions" in text
    assert "2 regressed, 2 accepted" in text


def test_malformed_and_mismatched_exceptions_rejected(tmp_path: Path):
    from scripts.benchmark.compare import ComparisonError
    from scripts.benchmark.exceptions import ExceptionError

    ref = _make_report(revision="rev-ref")
    ref_fp = reference_report_fingerprint(ref)
    cand = _make_report(revision="rev-cand")

    base_entry = {
        "reference": "rev-ref",
        "reference_fingerprint": ref_fp,
        "case": "05-bone-crypt",
        "strategy": "floor-boundary",
        "metric": "structural_walls.recall",
        "bound": 0.75,
        "reason": "Valid reason",
    }

    parse_bad_payloads = [
        ("not-an-object", ["bad"]),
        ("wrong-version", {"version": 2, "exceptions": []}),
        ("unknown-top-key", {"version": 1, "exceptions": [], "extra": True}),
        (
            "missing-fingerprint",
            {
                "version": 1,
                "exceptions": [
                    {k: v for k, v in base_entry.items() if k != "reference_fingerprint"}
                ],
            },
        ),
        (
            "bad-fingerprint",
            {"version": 1, "exceptions": [{**base_entry, "reference_fingerprint": "not-a-sha"}]},
        ),
        (
            "missing-reason",
            {"version": 1, "exceptions": [{k: v for k, v in base_entry.items() if k != "reason"}]},
        ),
        ("empty-reason", {"version": 1, "exceptions": [{**base_entry, "reason": "   "}]}),
        ("unknown-entry-key", {"version": 1, "exceptions": [{**base_entry, "min": 0.5}]}),
        (
            "unknown-strategy",
            {"version": 1, "exceptions": [{**base_entry, "strategy": "centerline"}]},
        ),
        ("bool-bound", {"version": 1, "exceptions": [{**base_entry, "bound": True}]}),
        ("str-bound", {"version": 1, "exceptions": [{**base_entry, "bound": "0.75"}]}),
    ]
    for name, payload in parse_bad_payloads:
        p = tmp_path / f"{name}.json"
        p.write_text(json.dumps(payload), encoding="utf8")
        with pytest.raises(ExceptionError):
            load_exceptions(p)

    # Mismatched reference (must never infer acceptance from earlier run), wrong fingerprint,
    # wrong case, unknown metric, fractional int bound, out-of-range wall bound, duplicate entry.
    compare_bad_entries = [
        ("earlier-reference", [{**base_entry, "reference": "rev-earlier"}]),
        ("wrong-fingerprint", [{**base_entry, "reference_fingerprint": "0" * 64}]),
        ("wrong-case", [{**base_entry, "case": "01-weeping-crypt"}]),
        ("unknown-metric", [{**base_entry, "metric": "sight.leaks"}]),
        ("fractional-int-bound", [{**base_entry, "metric": "portals.fn", "bound": 1.5}]),
        ("negative-int-bound", [{**base_entry, "metric": "near_misses", "bound": -1}]),
        ("wall-bound-over-1", [{**base_entry, "bound": 1.2}]),
        ("duplicate", [base_entry, base_entry]),
    ]
    for name, entries in compare_bad_entries:
        p = tmp_path / f"{name}.json"
        p.write_text(json.dumps({"version": 1, "exceptions": entries}), encoding="utf8")
        loaded = load_exceptions(p)
        with pytest.raises(ComparisonError):
            compare_reports(ref, cand, exceptions=loaded)


def _setup_synthetic_case(tmp_path: Path, case) -> Path:
    import numpy as np
    from PIL import Image

    img_path = tmp_path / case.image
    key_path = tmp_path / case.key
    img_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.parent.mkdir(parents=True, exist_ok=True)

    arr = np.full((400, 400, 3), 24, dtype=np.uint8)
    arr[80:320, 80:320] = 215
    Image.fromarray(arr).save(img_path)

    uvtt = {
        "format": 0.3,
        "resolution": {
            "map_origin": {"x": 0, "y": 0},
            "map_size": {"x": 10, "y": 10},
            "pixels_per_grid": 40,
        },
        "line_of_sight": [
            [
                {"x": 2.0, "y": 2.0},
                {"x": 8.0, "y": 2.0},
                {"x": 8.0, "y": 8.0},
                {"x": 2.0, "y": 8.0},
                {"x": 2.0, "y": 2.0},
            ]
        ],
        "objects_line_of_sight": [],
        "portals": [],
        "lights": [],
    }
    key_path.write_text(json.dumps(uvtt), encoding="utf8")
    return key_path


def test_cli_exit_codes_with_and_without_reviewed_exceptions(tmp_path: Path, capsys):
    from scripts.benchmark.runner import CASES

    case = CASES[4]
    key_path = _setup_synthetic_case(tmp_path, case)
    original_key_bytes = key_path.read_bytes()

    ref_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(ref_dir)])
    capsys.readouterr()

    # Simulate a reference where paired-edges had structural recall 0.5 (candidate has 0.0).
    report_path = ref_dir / "report.json"
    saved = json.loads(report_path.read_text(encoding="utf8"))
    ref_rev = saved["revision"]
    saved["cases"][0]["strategies"]["paired-edges"]["structural_walls"]["recall"] = 0.5
    report_path.write_text(json.dumps(saved, indent=2), encoding="utf8")
    ref_fp = reference_report_fingerprint(saved)
    original_report_bytes = report_path.read_bytes()

    # 1. Without --exceptions -> exit 1 (regression).
    with pytest.raises(SystemExit) as exc:
        main(["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir), "--json"])
    assert exc.value.code == 1
    payload_no_exc = json.loads(capsys.readouterr().out)
    assert payload_no_exc["status"] == "regression"

    # 2. With valid exact-bound exception -> exit 0 (pass) and accepted verdict visible.
    exc_ok = tmp_path / "exc-ok.json"
    exc_ok.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": ref_rev,
                        "reference_fingerprint": ref_fp,
                        "case": case.id,
                        "strategy": "paired-edges",
                        "metric": "structural_walls.recall",
                        "bound": 0.0,
                        "reason": "Reviewed paired-edges recall tradeoff",
                    }
                ],
            }
        ),
        encoding="utf8",
    )
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--compare",
            str(ref_dir),
            "--exceptions",
            str(exc_ok),
            "--json",
        ]
    )
    payload_ok = json.loads(capsys.readouterr().out)
    assert payload_ok["status"] == "pass"
    assert payload_ok["exit_code"] == 0
    assert payload_ok["summary"]["metrics_accepted"] == 1
    assert (
        payload_ok["exceptions"]["applied"][0]["reason"] == "Reviewed paired-edges recall tradeoff"
    )

    # 3. With bound just above candidate value (0.0001 > 0.0) -> exit 1.
    exc_tight = tmp_path / "exc-tight.json"
    exc_tight.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": ref_rev,
                        "reference_fingerprint": ref_fp,
                        "case": case.id,
                        "strategy": "paired-edges",
                        "metric": "structural_walls.recall",
                        "bound": 0.0001,
                        "reason": "Too tight",
                    }
                ],
            }
        ),
        encoding="utf8",
    )
    with pytest.raises(SystemExit) as exc_t:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--compare",
                str(ref_dir),
                "--exceptions",
                str(exc_tight),
            ]
        )
    assert exc_t.value.code == 1
    assert "exceeded bound >= 0.0001" in capsys.readouterr().out

    # 4. With mismatched reference -> exit 2, empty stdout, diagnostic on stderr.
    exc_bad_ref = tmp_path / "exc-bad-ref.json"
    exc_bad_ref.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": "different-rev",
                        "reference_fingerprint": ref_fp,
                        "case": case.id,
                        "strategy": "paired-edges",
                        "metric": "structural_walls.recall",
                        "bound": 0.0,
                        "reason": "From earlier run",
                    }
                ],
            }
        ),
        encoding="utf8",
    )
    with pytest.raises(SystemExit) as exc_r:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--compare",
                str(ref_dir),
                "--exceptions",
                str(exc_bad_ref),
                "--json",
            ]
        )
    assert exc_r.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "mismatched reference" in captured.err.lower()

    # 5. --exceptions without --compare -> exit 2.
    with pytest.raises(SystemExit) as exc_nc:
        main(["--benchmark", str(tmp_path), "--case", "05", "--exceptions", str(exc_ok)])
    assert exc_nc.value.code == 2
    captured_nc = capsys.readouterr()
    assert captured_nc.out == ""
    assert "--compare" in captured_nc.err

    # 6. Neither answer key nor saved reference was modified.
    assert key_path.read_bytes() == original_key_bytes
    assert report_path.read_bytes() == original_report_bytes


def test_cli_exceptions_and_probes_together(tmp_path: Path, capsys):
    from scripts.benchmark.runner import CASES

    case = CASES[4]
    _setup_synthetic_case(tmp_path, case)

    probes_path = tmp_path / "probes.json"
    probes_path.write_text(
        json.dumps(
            {
                "version": 1,
                "probes": [
                    {
                        "id": "p-clear",
                        "case": case.id,
                        "kind": "sight",
                        "from": [3.0, 5.0],
                        "to": [7.0, 5.0],
                        "expected": "clear",
                        "portals": "closed",
                    },
                    {
                        "id": "p-blocked",
                        "case": case.id,
                        "kind": "sight",
                        "from": [1.0, 5.0],
                        "to": [5.0, 5.0],
                        "expected": "blocked",
                        "portals": "closed",
                    },
                ],
            }
        ),
        encoding="utf8",
    )

    ref_dir = tmp_path / "reference"
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--probes",
            str(probes_path),
            "--render",
            str(ref_dir),
        ]
    )
    capsys.readouterr()

    report_path = ref_dir / "report.json"
    saved = json.loads(report_path.read_text(encoding="utf8"))
    ref_rev = saved["revision"]
    saved["cases"][0]["strategies"]["paired-edges"]["structural_walls"]["recall"] = 0.5
    report_path.write_text(json.dumps(saved, indent=2), encoding="utf8")
    ref_fp = reference_report_fingerprint(saved)

    exc_path = tmp_path / "exc.json"
    exc_path.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": ref_rev,
                        "reference_fingerprint": ref_fp,
                        "case": case.id,
                        "strategy": "paired-edges",
                        "metric": "structural_walls.recall",
                        "bound": 0.0,
                        "reason": "Reviewed paired-edges recall tradeoff",
                    }
                ],
            }
        ),
        encoding="utf8",
    )

    # 1. Accepted wall-score exception + unchanged probes (including existing failure) -> exit 0.
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "05",
            "--compare",
            str(ref_dir),
            "--probes",
            str(probes_path),
            "--exceptions",
            str(exc_path),
            "--json",
        ]
    )
    payload_pass = json.loads(capsys.readouterr().out)
    assert payload_pass["status"] == "pass"
    assert payload_pass["exit_code"] == 0
    assert payload_pass["summary"]["metrics_accepted"] == 1
    assert payload_pass["summary"]["probes_regressed"] == 0
    assert payload_pass["summary"]["probes_existing_failures"] >= 1

    # 2. Mutating the saved reference invalidates the old exception (exit 2), and a
    # refreshed exception for the new reference still cannot suppress a sight leak (exit 1).
    for p in saved["cases"][0]["strategies"]["paired-edges"]["probes"]:
        if p["id"] == "p-blocked":
            p["passed"] = True
            p["actual"] = "blocked"
    report_path.write_text(json.dumps(saved, indent=2), encoding="utf8")

    with pytest.raises(SystemExit) as exc_stale:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--compare",
                str(ref_dir),
                "--probes",
                str(probes_path),
                "--exceptions",
                str(exc_path),
                "--json",
            ]
        )
    assert exc_stale.value.code == 2
    capsys.readouterr()

    exc_path.write_text(
        json.dumps(
            {
                "version": 1,
                "exceptions": [
                    {
                        "reference": ref_rev,
                        "reference_fingerprint": reference_report_fingerprint(saved),
                        "case": case.id,
                        "strategy": "paired-edges",
                        "metric": "structural_walls.recall",
                        "bound": 0.0,
                        "reason": "Reviewed paired-edges recall tradeoff",
                    }
                ],
            }
        ),
        encoding="utf8",
    )

    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--compare",
                str(ref_dir),
                "--probes",
                str(probes_path),
                "--exceptions",
                str(exc_path),
                "--json",
            ]
        )
    assert exc.value.code == 1
    payload_fail = json.loads(capsys.readouterr().out)
    assert payload_fail["status"] == "regression"
    assert payload_fail["summary"]["metrics_accepted"] == 1
    assert payload_fail["summary"]["probes_regressed"] == 1
    pe_track = payload_fail["cases"][0]["strategies"]["paired-edges"]
    assert pe_track["metrics_status"] == "pass"
    assert pe_track["probes_status"] == "regression"
    assert pe_track["status"] == "regression"
