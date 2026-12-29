"""Compare benchmark runs against a saved reference report and flag regressions."""

import math
from dataclasses import dataclass
from typing import Any, Literal

from scripts.benchmark.exceptions import (
    ExceptionError,
    ReviewedException,
    bound_allows,
    reference_report_fingerprint,
    validate_exceptions,
)
from scripts.benchmark.probes import (
    ProbeError,
    compare_probe_lists,
    format_probe_comparison_lines,
)

MetricDirection = Literal["higher", "lower"]
MetricKind = Literal["float", "int"]
MetricVerdict = Literal["unchanged", "improved", "accepted", "regressed"]

REQUIRED_STRATEGIES: tuple[str, ...] = ("floor-boundary", "paired-edges")


class ComparisonError(ValueError):
    """Raised when a benchmark comparison is invalid or incomplete (CLI exit code 2)."""


@dataclass(frozen=True)
class MetricSpec:
    name: str
    path: tuple[str, ...]
    direction: MetricDirection
    kind: MetricKind
    label: str


METRIC_SPECS: tuple[MetricSpec, ...] = (
    MetricSpec(
        "structural_walls.precision",
        ("structural_walls", "precision"),
        "higher",
        "float",
        "structural precision",
    ),
    MetricSpec(
        "structural_walls.recall",
        ("structural_walls", "recall"),
        "higher",
        "float",
        "structural recall",
    ),
    MetricSpec(
        "structural_walls.f1",
        ("structural_walls", "f1"),
        "higher",
        "float",
        "structural F1",
    ),
    MetricSpec(
        "walls.precision",
        ("walls", "precision"),
        "higher",
        "float",
        "combined precision",
    ),
    MetricSpec(
        "walls.recall",
        ("walls", "recall"),
        "higher",
        "float",
        "combined recall",
    ),
    MetricSpec(
        "walls.f1",
        ("walls", "f1"),
        "higher",
        "float",
        "combined F1",
    ),
    MetricSpec(
        "portals.tp",
        ("portals", "tp"),
        "higher",
        "int",
        "matched portals",
    ),
    MetricSpec(
        "portals.fn",
        ("portals", "fn"),
        "lower",
        "int",
        "missed portals",
    ),
    MetricSpec(
        "portals.fp",
        ("portals", "fp"),
        "lower",
        "int",
        "extra portals",
    ),
    MetricSpec(
        "near_misses",
        ("near_misses",),
        "lower",
        "int",
        "near-miss ends",
    ),
    MetricSpec(
        "max_dent",
        ("max_dent",),
        "lower",
        "float",
        "max dent",
    ),
)


def _require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ComparisonError(f"Invalid {label}: expected an object.")
    return value


def _require_finite_float(
    value: Any,
    label: str,
    *,
    min_val: float | None = None,
    max_val: float | None = None,
    strictly_positive: bool = False,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ComparisonError(f"Invalid numeric value for {label}: {value!r}.")
    num = float(value)
    if not math.isfinite(num):
        raise ComparisonError(f"Non-finite value for {label}: {value!r}.")
    if strictly_positive and num <= 0.0:
        raise ComparisonError(f"Out-of-range value for {label}: {value!r} (must be > 0).")
    if min_val is not None and num < min_val:
        raise ComparisonError(f"Out-of-range value for {label}: {value!r} (must be >= {min_val}).")
    if max_val is not None and num > max_val:
        raise ComparisonError(f"Out-of-range value for {label}: {value!r} (must be <= {max_val}).")
    return num


def _require_non_negative_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ComparisonError(f"Invalid integer value for {label}: {value!r}.")
    if value < 0:
        raise ComparisonError(f"Out-of-range value for {label}: {value!r} (must be >= 0).")
    return value


def _extract_metric(scores: dict[str, Any], spec: MetricSpec, context: str) -> float | int:
    current: Any = scores
    for key in spec.path:
        if not isinstance(current, dict) or key not in current:
            raise ComparisonError(f"Missing metric {spec.name!r} in {context}.")
        current = current[key]
    label = f"{spec.name!r} in {context}"
    if spec.kind == "int":
        return _require_non_negative_int(current, label)
    if spec.name.startswith(("structural_walls.", "walls.")):
        return _require_finite_float(current, label, min_val=0.0, max_val=1.0)
    return _require_finite_float(current, label, min_val=0.0)


def _metric_verdict(
    old: float | int, new: float | int, direction: MetricDirection
) -> MetricVerdict:
    if new == old:
        return "unchanged"
    if direction == "higher":
        return "improved" if new > old else "regressed"
    return "improved" if new < old else "regressed"


def _index_cases(report: dict[str, Any], label: str) -> dict[str, dict[str, Any]]:
    cases = report.get("cases")
    if not isinstance(cases, list):
        raise ComparisonError(f"Invalid {label} report: missing 'cases' list.")
    indexed: dict[str, dict[str, Any]] = {}
    for entry in cases:
        item = _require_mapping(entry, f"{label} case entry")
        case_id = item.get("id")
        if not isinstance(case_id, str) or not case_id:
            raise ComparisonError(f"Invalid {label} case entry: missing 'id'.")
        if case_id in indexed:
            raise ComparisonError(f"Duplicate case {case_id!r} in {label} report.")
        indexed[case_id] = item
    return indexed


def _validate_tolerances(ref_tol: Any, cand_tol: Any) -> None:
    ref = _require_mapping(ref_tol, "reference tolerances")
    cand = _require_mapping(cand_tol, "candidate tolerances")
    for key in ("wall", "portal", "light"):
        if key not in ref or key not in cand:
            raise ComparisonError(f"Missing {key!r} tolerance in report metadata.")
        ref_val = _require_finite_float(ref[key], f"reference {key!r} tolerance", min_val=0.0)
        cand_val = _require_finite_float(cand[key], f"candidate {key!r} tolerance", min_val=0.0)
        if not math.isclose(ref_val, cand_val, rel_tol=1e-9, abs_tol=1e-9):
            raise ComparisonError(
                f"Incompatible {key} tolerance: reference={ref[key]!r}, candidate={cand[key]!r}."
            )


def _validate_confirmed_grid(case_id: str, ref_grid: Any, cand_grid: Any) -> None:
    ref = _require_mapping(ref_grid, f"reference confirmed_grid for {case_id}")
    cand = _require_mapping(cand_grid, f"candidate confirmed_grid for {case_id}")
    for key in ("pixels_per_grid", "map_size", "image_size"):
        if key not in ref or key not in cand:
            raise ComparisonError(f"Missing confirmed_grid.{key} for case {case_id!r}.")
    ref_ppg = _require_finite_float(
        ref["pixels_per_grid"],
        f"reference confirmed_grid.pixels_per_grid for {case_id!r}",
        strictly_positive=True,
    )
    cand_ppg = _require_finite_float(
        cand["pixels_per_grid"],
        f"candidate confirmed_grid.pixels_per_grid for {case_id!r}",
        strictly_positive=True,
    )
    if not math.isclose(ref_ppg, cand_ppg, rel_tol=1e-9, abs_tol=1e-9):
        raise ComparisonError(
            f"Incompatible confirmed grid for {case_id!r}: "
            f"reference={ref['pixels_per_grid']!r}, candidate={cand['pixels_per_grid']!r}."
        )
    ref_map = _require_mapping(ref["map_size"], f"reference confirmed_grid.map_size for {case_id}")
    cand_map = _require_mapping(
        cand["map_size"], f"candidate confirmed_grid.map_size for {case_id}"
    )
    ref_img = _require_mapping(
        ref["image_size"], f"reference confirmed_grid.image_size for {case_id}"
    )
    cand_img = _require_mapping(
        cand["image_size"], f"candidate confirmed_grid.image_size for {case_id}"
    )
    for axis in ("x", "y"):
        _require_finite_float(
            ref_map.get(axis), f"reference map_size.{axis} for {case_id!r}", strictly_positive=True
        )
        _require_finite_float(
            cand_map.get(axis), f"candidate map_size.{axis} for {case_id!r}", strictly_positive=True
        )
    for dim in ("width", "height"):
        ref_dim = _require_non_negative_int(
            ref_img.get(dim), f"reference image_size.{dim} for {case_id!r}"
        )
        cand_dim = _require_non_negative_int(
            cand_img.get(dim), f"candidate image_size.{dim} for {case_id!r}"
        )
        if ref_dim <= 0 or cand_dim <= 0:
            raise ComparisonError(f"Out-of-range image_size.{dim} for {case_id!r}: must be > 0.")
    if ref_map != cand_map or ref_img != cand_img:
        raise ComparisonError(
            f"Incompatible grid dimensions for {case_id!r}: "
            f"reference=({ref['map_size']}, {ref['image_size']}), "
            f"candidate=({cand['map_size']}, {cand['image_size']})."
        )


def _validate_fingerprints(case_id: str, ref_fp: Any, cand_fp: Any) -> None:
    ref = _require_mapping(ref_fp, f"reference fingerprints for {case_id}")
    cand = _require_mapping(cand_fp, f"candidate fingerprints for {case_id}")
    for key in ("input_sha256", "key_sha256"):
        if not isinstance(ref.get(key), str) or not ref.get(key):
            raise ComparisonError(f"Missing reference {key} for case {case_id!r}.")
        if not isinstance(cand.get(key), str) or not cand.get(key):
            raise ComparisonError(f"Missing candidate {key} for case {case_id!r}.")
        if ref[key] != cand[key]:
            raise ComparisonError(
                f"Incompatible {key} for case {case_id!r}: "
                f"reference={ref[key][:12]}, candidate={cand[key][:12]}."
            )


def _compare_track(
    case_id: str,
    track_name: str,
    old_strategy: str,
    new_strategy: str,
    old_scores: dict[str, Any],
    new_scores: dict[str, Any],
    *,
    exception_index: dict[tuple[str, str, str], ReviewedException] | None = None,
    applied_exceptions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    metrics: dict[str, dict[str, Any]] = {}
    metrics_regressed = False
    for spec in METRIC_SPECS:
        old_val = _extract_metric(old_scores, spec, f"reference {case_id}/{old_strategy}")
        new_val = _extract_metric(new_scores, spec, f"candidate {case_id}/{new_strategy}")
        delta: float | int = new_val - old_val
        verdict = _metric_verdict(old_val, new_val, spec.direction)
        exc_info: dict[str, Any] | None = None
        if verdict == "regressed":
            exc = exception_index.get((case_id, track_name, spec.name)) if exception_index else None
            if exc is not None:
                within = bound_allows(new_val, exc.bound, spec.direction)
                exc_info = {
                    "reference": exc.reference,
                    "reference_fingerprint": exc.reference_fingerprint,
                    "bound": exc.bound,
                    "reason": exc.reason,
                    "within_bound": within,
                }
                if within:
                    verdict = "accepted"
                    if applied_exceptions is not None:
                        applied_exceptions.append(
                            {
                                "reference": exc.reference,
                                "reference_fingerprint": exc.reference_fingerprint,
                                "case": case_id,
                                "strategy": track_name,
                                "metric": spec.name,
                                "old": old_val,
                                "new": new_val,
                                "delta": delta,
                                "bound": exc.bound,
                                "direction": spec.direction,
                                "reason": exc.reason,
                            }
                        )
                else:
                    metrics_regressed = True
            else:
                metrics_regressed = True
        metric_entry: dict[str, Any] = {
            "old": old_val,
            "new": new_val,
            "delta": delta,
            "direction": spec.direction,
            "verdict": verdict,
        }
        if exc_info is not None:
            metric_entry["exception"] = exc_info
        metrics[spec.name] = metric_entry
    try:
        compared_probes, probe_counts = compare_probe_lists(
            old_scores.get("probes"),
            new_scores.get("probes"),
            context=f"{case_id}/{track_name}",
        )
    except ProbeError as err:
        raise ComparisonError(str(err)) from err
    probes_regressed = probe_counts["regressed"] > 0
    return {
        "track": track_name,
        "strategy_used": {"old": old_strategy, "new": new_strategy},
        "status": "regression" if (metrics_regressed or probes_regressed) else "pass",
        "metrics_status": "regression" if metrics_regressed else "pass",
        "probes_status": "regression" if probes_regressed else "pass",
        "probes_existing_failures": probe_counts["existing_failure"],
        "object_outlines": {
            "old": old_scores.get("object_outlines"),
            "new": new_scores.get("object_outlines"),
        },
        "metrics": metrics,
        "probes": compared_probes,
    }


def validate_reference_report(
    reference: dict[str, Any],
    *,
    expected_version: int,
    expected_tolerances: dict[str, float],
    expected_probe_version: int,
    required_case_ids: list[str],
) -> dict[str, dict[str, Any]]:
    """Validate reference report metadata and required case presence before running detection."""
    ref = _require_mapping(reference, "reference report")
    if ref.get("version") != expected_version:
        raise ComparisonError(
            f"Unsupported reference report version: {ref.get('version')!r} "
            f"(expected {expected_version})."
        )
    if not isinstance(ref.get("revision"), str) or not ref.get("revision"):
        raise ComparisonError("Reference report is missing a valid 'revision'.")
    _validate_tolerances(ref.get("tolerances"), expected_tolerances)
    if ref.get("probe_version") != expected_probe_version:
        raise ComparisonError(
            f"Incompatible probe_version: reference={ref.get('probe_version')!r}, "
            f"expected={expected_probe_version!r}."
        )
    ref_cases = _index_cases(ref, "reference")
    missing = [cid for cid in required_case_ids if cid not in ref_cases]
    if missing:
        raise ComparisonError(f"Reference report is missing selected case(s): {', '.join(missing)}")
    skipped = [cid for cid in required_case_ids if "skipped" in ref_cases[cid]]
    if skipped:
        raise ComparisonError(
            f"Reference report has skipped/incomplete case(s): {', '.join(skipped)}"
        )
    for cid in required_case_ids:
        ref_case = ref_cases[cid]
        _validate_fingerprints(cid, ref_case.get("fingerprints"), ref_case.get("fingerprints"))
        _validate_confirmed_grid(
            cid, ref_case.get("confirmed_grid"), ref_case.get("confirmed_grid")
        )
        ref_strats = _require_mapping(ref_case.get("strategies"), f"reference strategies for {cid}")
        for strat in REQUIRED_STRATEGIES:
            if strat not in ref_strats:
                raise ComparisonError(f"Reference case {cid!r} is missing strategy {strat!r}.")
            scores = _require_mapping(ref_strats[strat], f"reference {cid}/{strat}")
            for spec in METRIC_SPECS:
                _extract_metric(scores, spec, f"reference {cid}/{strat}")
        ref_auto = ref_case.get("auto_strategy")
        if not isinstance(ref_auto, str) or ref_auto not in ref_strats:
            raise ComparisonError(f"Reference case {cid!r} has invalid auto_strategy {ref_auto!r}.")
    return ref_cases


def validate_case_inputs(
    case_id: str,
    ref_case: dict[str, Any],
    *,
    fingerprints: dict[str, str],
    confirmed_grid: dict[str, Any],
) -> None:
    """Validate candidate case fingerprints and confirmed grid against a reference case."""
    _validate_fingerprints(case_id, ref_case.get("fingerprints"), fingerprints)
    _validate_confirmed_grid(case_id, ref_case.get("confirmed_grid"), confirmed_grid)


def compare_reports(
    reference: dict[str, Any],
    candidate: dict[str, Any],
    *,
    case_ids: list[str] | None = None,
    reference_path: str | None = None,
    expected_version: int | None = None,
    exceptions: list[ReviewedException] | None = None,
    exceptions_path: str | None = None,
) -> dict[str, Any]:
    """Compare candidate benchmark report against reference by case ID."""
    ref = _require_mapping(reference, "reference report")
    cand = _require_mapping(candidate, "candidate report")

    cand_version = cand.get("version")
    if expected_version is not None and cand_version != expected_version:
        raise ComparisonError(
            f"Unsupported candidate report version: {cand_version!r} (expected {expected_version})."
        )
    if ref.get("version") != cand_version:
        raise ComparisonError(
            f"Incompatible report version: reference={ref.get('version')!r}, "
            f"candidate={cand_version!r}."
        )
    if not isinstance(ref.get("revision"), str) or not ref.get("revision"):
        raise ComparisonError("Reference report is missing a valid 'revision'.")
    if not isinstance(cand.get("revision"), str) or not cand.get("revision"):
        raise ComparisonError("Candidate report is missing a valid 'revision'.")
    _validate_tolerances(ref.get("tolerances"), cand.get("tolerances"))
    if ref.get("probe_version") != cand.get("probe_version"):
        raise ComparisonError(
            f"Incompatible probe_version: reference={ref.get('probe_version')!r}, "
            f"candidate={cand.get('probe_version')!r}."
        )

    ref_cases = _index_cases(ref, "reference")
    cand_cases = _index_cases(cand, "candidate")
    selected_ids = list(case_ids) if case_ids is not None else list(cand_cases.keys())
    if not selected_ids:
        raise ComparisonError("No cases selected for comparison.")

    ref_fingerprint = reference_report_fingerprint(ref)
    exception_index: dict[tuple[str, str, str], ReviewedException] = {}
    if exceptions is not None:
        try:
            exception_index = validate_exceptions(
                exceptions,
                reference_revision=ref["revision"],
                reference_fingerprint=ref_fingerprint,
                case_ids=selected_ids,
                metric_kinds={spec.name: spec.kind for spec in METRIC_SPECS},
            )
        except ExceptionError as err:
            raise ComparisonError(str(err)) from err

    compared_cases: list[dict[str, Any]] = []
    applied_exceptions: list[dict[str, Any]] = []
    metrics_regressed = 0
    metrics_accepted = 0
    metrics_improved = 0
    metrics_unchanged = 0
    probes_regressed = 0
    probes_fixed = 0
    probes_existing_failures = 0
    probes_passed = 0
    cases_regressed = 0

    for cid in selected_ids:
        if cid not in cand_cases:
            raise ComparisonError(f"Candidate report is missing selected case {cid!r}.")
        if cid not in ref_cases:
            raise ComparisonError(f"Reference report is missing selected case {cid!r}.")
        ref_case = ref_cases[cid]
        cand_case = cand_cases[cid]
        if "skipped" in cand_case:
            raise ComparisonError(f"Candidate case {cid!r} is incomplete: {cand_case['skipped']}.")
        if "skipped" in ref_case:
            raise ComparisonError(f"Reference case {cid!r} is incomplete: {ref_case['skipped']}.")

        _validate_fingerprints(cid, ref_case.get("fingerprints"), cand_case.get("fingerprints"))
        _validate_confirmed_grid(
            cid, ref_case.get("confirmed_grid"), cand_case.get("confirmed_grid")
        )

        ref_strats = _require_mapping(ref_case.get("strategies"), f"reference strategies for {cid}")
        cand_strats = _require_mapping(
            cand_case.get("strategies"), f"candidate strategies for {cid}"
        )
        for strat in REQUIRED_STRATEGIES:
            if strat not in ref_strats:
                raise ComparisonError(f"Reference case {cid!r} is missing strategy {strat!r}.")
            if strat not in cand_strats:
                raise ComparisonError(f"Candidate case {cid!r} is missing strategy {strat!r}.")

        ref_auto = ref_case.get("auto_strategy")
        cand_auto = cand_case.get("auto_strategy")
        if not isinstance(ref_auto, str) or ref_auto not in ref_strats:
            raise ComparisonError(f"Reference case {cid!r} has invalid auto_strategy {ref_auto!r}.")
        if not isinstance(cand_auto, str) or cand_auto not in cand_strats:
            raise ComparisonError(
                f"Candidate case {cid!r} has invalid auto_strategy {cand_auto!r}."
            )

        tracks: dict[str, dict[str, Any]] = {}
        for strat in REQUIRED_STRATEGIES:
            tracks[strat] = _compare_track(
                cid,
                strat,
                strat,
                strat,
                ref_strats[strat],
                cand_strats[strat],
                exception_index=exception_index,
                applied_exceptions=applied_exceptions,
            )
        tracks["auto"] = _compare_track(
            cid,
            "auto",
            ref_auto,
            cand_auto,
            ref_strats[ref_auto],
            cand_strats[cand_auto],
            exception_index=exception_index,
            applied_exceptions=applied_exceptions,
        )

        case_regressed = False
        for track in tracks.values():
            if track["status"] == "regression":
                case_regressed = True
            for m in track["metrics"].values():
                if m["verdict"] == "regressed":
                    metrics_regressed += 1
                elif m["verdict"] == "accepted":
                    metrics_accepted += 1
                elif m["verdict"] == "improved":
                    metrics_improved += 1
                else:
                    metrics_unchanged += 1
            for p in track["probes"]:
                if p["verdict"] == "regressed":
                    probes_regressed += 1
                elif p["verdict"] == "fixed":
                    probes_fixed += 1
                elif p["verdict"] == "existing_failure":
                    probes_existing_failures += 1
                else:
                    probes_passed += 1

        if case_regressed:
            cases_regressed += 1

        compared_cases.append(
            {
                "id": cid,
                "group": cand_case.get("group", ref_case.get("group", "core")),
                "status": "regression" if case_regressed else "pass",
                "fingerprints": dict(cand_case["fingerprints"]),
                "confirmed_grid": dict(cand_case["confirmed_grid"]),
                "auto_strategy": {
                    "old": ref_auto,
                    "new": cand_auto,
                    "switched": ref_auto != cand_auto,
                },
                "grid": {
                    "old": ref_case.get("grid"),
                    "new": cand_case.get("grid"),
                },
                "lights": {
                    "old": ref_case.get("lights"),
                    "new": cand_case.get("lights"),
                },
                "strategies": tracks,
            }
        )

    scope = str(cand.get("scope", "focused" if case_ids else "full"))
    overall_regressed = cases_regressed > 0
    return {
        "version": cand_version,
        "status": "regression" if overall_regressed else "pass",
        "exit_code": 1 if overall_regressed else 0,
        "scope": scope,
        "full_suite": scope == "full",
        "selectors": list(cand.get("selectors", [])),
        "case_ids": selected_ids,
        "reference": {
            "path": reference_path,
            "revision": ref["revision"],
            "fingerprint": ref_fingerprint,
            "scope": ref.get("scope"),
        },
        "candidate": {
            "revision": cand["revision"],
            "scope": scope,
        },
        "tolerances": dict(cand["tolerances"]),
        "probe_version": cand["probe_version"],
        "summary": {
            "cases_total": len(compared_cases),
            "cases_passed": len(compared_cases) - cases_regressed,
            "cases_regressed": cases_regressed,
            "metrics_regressed": metrics_regressed,
            "metrics_accepted": metrics_accepted,
            "metrics_improved": metrics_improved,
            "metrics_unchanged": metrics_unchanged,
            "probes_regressed": probes_regressed,
            "probes_fixed": probes_fixed,
            "probes_existing_failures": probes_existing_failures,
            "probes_passed": probes_passed,
        },
        "exceptions": {
            "path": exceptions_path,
            "applied": applied_exceptions,
        },
        "cases": compared_cases,
    }


def _fmt_num(value: float | int, kind: MetricKind, *, precision: int = 3) -> str:
    if kind == "int":
        return str(int(value))
    return f"{float(value):.{precision}f}"


def _fmt_delta(delta: float | int, kind: MetricKind, *, precision: int = 3) -> str:
    if kind == "int":
        return f"{int(delta):+d}"
    return f"{float(delta):+.{precision}f}"


def _pick_precision(
    old: float | int,
    new: float | int,
    kind: MetricKind,
    *,
    bound: float | int | None = None,
) -> int:
    if kind == "int":
        return 3
    prec = 3
    if old != new:
        delta = abs(float(new) - float(old))
        for p in (3, 4, 5, 6, 8):
            if f"{float(old):.{p}f}" != f"{float(new):.{p}f}" and f"{delta:.{p}f}" != (
                "0." + "0" * p
            ):
                prec = p
                break
        else:
            prec = 10
    if bound is not None and float(new) != float(bound):
        for p in (prec, 4, 5, 6, 8, 10):
            if p >= prec and f"{float(new):.{p}f}" != f"{float(bound):.{p}f}":
                return p
        return 10
    return prec


def _fmt_grid(grid: dict[str, Any] | None) -> str:
    if not grid:
        return "n/a"
    runners = ", ".join(map(str, grid.get("runners_up", []))) or "none"
    offered = "offered" if grid.get("key_offered") else "not offered"
    return (
        f"top {grid.get('top') or 'none'}, runners-up {runners}"
        f" | answer key {grid.get('answer_key', 0):g}: {offered}"
    )


def _fmt_lights(lights: dict[str, Any] | None) -> str:
    if not lights:
        return "n/a"
    if lights.get("scored"):
        total = int(lights["tp"]) + int(lights["fn"])
        return f"{lights['tp']}/{total}, {lights['fp']} extra"
    return f"not scored ({lights.get('fp', 0)} detected)"


def _fmt_outlines(outlines: dict[str, Any] | None) -> str:
    if not outlines:
        return "n/a"
    return (
        f"{outlines['draft_count']} ({outlines['draft_length']:.1f} grid) "
        f"F1 {outlines['f1']:.3f} (P {outlines['precision']:.3f} R {outlines['recall']:.3f})"
    )


def _format_case(case: dict[str, Any]) -> list[str]:
    status_tag = "REGRESSION" if case["status"] == "regression" else "PASS"
    auto = case["auto_strategy"]
    if auto["switched"]:
        auto_text = f"auto {auto['old']} -> {auto['new']} (SWITCHED)"
    else:
        auto_text = f"auto {auto['new']}"
    lines = [f"  {case['id']:<26} {status_tag} | {auto_text}"]
    fp = case.get("fingerprints") or {}
    if fp:
        lines.append(
            f"    fingerprints: input {fp.get('input_sha256', 'n/a')}"
            f" | key {fp.get('key_sha256', 'n/a')}"
        )

    grid_old, grid_new = _fmt_grid(case["grid"]["old"]), _fmt_grid(case["grid"]["new"])
    if grid_old == grid_new:
        lines.append(f"    grid (px): {grid_new}")
    else:
        lines.append(f"    grid (px): {grid_old} -> {grid_new}")

    lights_old, lights_new = _fmt_lights(case["lights"]["old"]), _fmt_lights(case["lights"]["new"])
    if lights_old == lights_new:
        lines.append(f"    lights: {lights_new}")
    else:
        lines.append(f"    lights: {lights_old} -> {lights_new}")

    spec_by_name = {spec.name: spec for spec in METRIC_SPECS}
    for track_name in ("floor-boundary", "paired-edges", "auto"):
        track = case["strategies"][track_name]
        track_tag = "REGRESSION" if track["status"] == "regression" else "PASS"
        used = track["strategy_used"]
        if track_name == "auto":
            strat_detail = (
                f" ({used['old']} -> {used['new']})"
                if used["old"] != used["new"]
                else f" ({used['new']})"
            )
        else:
            strat_detail = ""
        lines.append(f"    {track_name}{strat_detail}: {track_tag}")
        out_old = _fmt_outlines(track["object_outlines"]["old"])
        out_new = _fmt_outlines(track["object_outlines"]["new"])
        if out_old == out_new:
            lines.append(f"      object outlines: {out_new}")
        else:
            lines.append(f"      object outlines: {out_old} -> {out_new}")
        for metric_name, entry in track["metrics"].items():
            spec = spec_by_name[metric_name]
            exc = entry.get("exception")
            prec = _pick_precision(
                entry["old"],
                entry["new"],
                spec.kind,
                bound=exc["bound"] if exc else None,
            )
            old_s = _fmt_num(entry["old"], spec.kind, precision=prec)
            new_s = _fmt_num(entry["new"], spec.kind, precision=prec)
            delta_s = _fmt_delta(entry["delta"], spec.kind, precision=prec)
            op = ">=" if spec.direction == "higher" else "<="
            if entry["verdict"] == "accepted" and exc:
                bound_s = _fmt_num(exc["bound"], spec.kind, precision=prec)
                verdict_s = f"ACCEPTED {op} {bound_s}: {exc['reason']}"
            elif entry["verdict"] == "regressed" and exc:
                bound_s = _fmt_num(exc["bound"], spec.kind, precision=prec)
                verdict_s = f"REGRESSION: exceeded bound {op} {bound_s}"
            elif entry["verdict"] == "regressed":
                verdict_s = "REGRESSION"
            else:
                verdict_s = entry["verdict"]
            lines.append(f"      {spec.label:<22} {old_s} -> {new_s} ({delta_s}) [{verdict_s}]")
        lines.extend(format_probe_comparison_lines(track.get("probes", [])))
    return lines


def format_comparison(comparison: dict[str, Any]) -> str:
    """Format a comparison result dict as a human-readable text report."""
    tol = comparison["tolerances"]
    ref = comparison["reference"]
    cand = comparison["candidate"]
    ref_loc = f" ({ref['path']})" if ref.get("path") else ""
    lines = [
        f"Benchmark comparison | reference rev {ref['revision']}{ref_loc}"
        f" vs candidate rev {cand['revision']}",
        f"Reference report sha256: {ref['fingerprint']}",
        f"Tolerances: wall {tol['wall']} grid, portals {tol['portal']}, lights {tol['light']}"
        f" | probe_version {comparison['probe_version']}",
    ]
    if comparison["full_suite"]:
        lines.append(f"Full-suite comparison ({comparison['summary']['cases_total']} case(s))")
    else:
        ids = ", ".join(comparison["case_ids"])
        lines.append(
            f"Focused comparison ({comparison['summary']['cases_total']} case(s): {ids})"
            " - not a full-suite pass"
        )

    cases = comparison["cases"]
    sections = [
        ("Core maps", [c for c in cases if c["group"] == "core"]),
        ("Extra maps", [c for c in cases if c["group"] == "extra"]),
        ("Generator maps (scored separately)", [c for c in cases if c["group"] == "generator"]),
    ]
    for title, group_cases in sections:
        if group_cases:
            lines += ["", title]
            for c in group_cases:
                lines.extend(_format_case(c))

    applied = comparison.get("exceptions", {}).get("applied", [])
    if applied:
        spec_by_name = {spec.name: spec for spec in METRIC_SPECS}
        lines += ["", "Accepted exceptions"]
        for item in applied:
            spec = spec_by_name[item["metric"]]
            prec = _pick_precision(item["old"], item["new"], spec.kind, bound=item["bound"])
            old_s = _fmt_num(item["old"], spec.kind, precision=prec)
            new_s = _fmt_num(item["new"], spec.kind, precision=prec)
            delta_s = _fmt_delta(item["delta"], spec.kind, precision=prec)
            bound_s = _fmt_num(item["bound"], spec.kind, precision=prec)
            op = ">=" if spec.direction == "higher" else "<="
            lines.append(
                f"  {item['case']} | {item['strategy']} | {item['metric']}: "
                f"{old_s} -> {new_s} ({delta_s}), bound {op} {bound_s} | {item['reason']}"
            )

    summary = comparison["summary"]
    overall = "REGRESSION" if comparison["status"] == "regression" else "PASS"
    scope_note = "" if comparison["full_suite"] else " (focused run; not a full-suite pass)"
    probe_total = (
        summary.get("probes_regressed", 0)
        + summary.get("probes_fixed", 0)
        + summary.get("probes_existing_failures", 0)
        + summary.get("probes_passed", 0)
    )
    probe_note = ""
    if probe_total:
        probe_note = (
            f" | probes: {summary['probes_regressed']} regressed, "
            f"{summary['probes_existing_failures']} existing failures, "
            f"{summary['probes_fixed']} fixed, {summary['probes_passed']} passed"
        )
    lines += [
        "",
        f"Overall: {overall}{scope_note} | "
        f"{summary['cases_passed']}/{summary['cases_total']} cases passed, "
        f"{summary['metrics_regressed']} regressed, "
        f"{summary.get('metrics_accepted', 0)} accepted, "
        f"{summary['metrics_improved']} improved, "
        f"{summary['metrics_unchanged']} unchanged{probe_note}",
    ]
    return "\n".join(lines)
