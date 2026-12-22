"""Reviewed gameplay probes for benchmark evaluation and regression checks.

Probes live separately from detector code and answer keys. They use grid-unit
coordinates and explicit expectations so gameplay checks remain independent of
wall-scoring tolerances and rounded F1 scores.
"""

import itertools
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from scripts.benchmark.enclosure import (
    EnclosureProbe,
    evaluate_enclosure_probe,
    parse_enclosure_probe,
)
from scripts.benchmark.geometry import (
    VALID_PORTAL_STATES as _VALID_PORTAL_STATES,
)
from scripts.benchmark.geometry import (
    Point,
    PortalState,
    collect_blocking_segments,
    parse_point,
)
from scripts.benchmark.geometry import (
    cross as _cross,
)
from scripts.benchmark.geometry import (
    project_point_to_segment as _project_point_to_segment,
)
from scripts.benchmark.geometry import (
    segment_intersection as _segment_intersection,
)
from scripts.benchmark.portals import (
    PortalProbe,
    evaluate_portal_probe,
    parse_portal_probe,
)
from scripts.benchmark.visibility import (
    VisibilityProbe,
    evaluate_visibility_probe,
    fog_viewpoint_slug,
    parse_visibility_probe,
)

PROBE_VERSION = 1

SightExpected = Literal["clear", "blocked"]

_VALID_SIGHT_EXPECTED = frozenset({"clear", "blocked"})


class ProbeError(ValueError):
    """Raised when a probe definition file or probe result is invalid."""


@dataclass(frozen=True)
class SightProbe:
    id: str
    case: str
    kind: Literal["sight"]
    start: Point
    end: Point
    expected: SightExpected
    portals: PortalState
    note: str = ""

    def definition_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "from": [self.start[0], self.start[1]],
            "to": [self.end[0], self.end[1]],
            "expected": self.expected,
            "portals": self.portals,
        }


Probe = SightProbe | EnclosureProbe | PortalProbe | VisibilityProbe


@dataclass(frozen=True)
class ProbeSet:
    version: int
    probes: tuple[Probe, ...]

    def for_case(self, case_id: str) -> list[Probe]:
        return [probe for probe in self.probes if probe.case == case_id]


def empty_probe_set() -> ProbeSet:
    return ProbeSet(version=PROBE_VERSION, probes=())


def _parse_sight_probe(raw: dict[str, Any], probe_id: str, case_id: str, note: str) -> SightProbe:
    start = parse_point(raw.get("from"), f"probe {probe_id!r} 'from'")
    end = parse_point(raw.get("to"), f"probe {probe_id!r} 'to'")
    if math.dist(start, end) <= 1e-9:
        raise ValueError(f"Invalid sight probe {probe_id!r}: zero-length line.")

    expected = raw.get("expected")
    if expected not in _VALID_SIGHT_EXPECTED:
        raise ValueError(
            f"Invalid expected outcome for probe {probe_id!r}: {expected!r} "
            "(expected 'clear' or 'blocked')."
        )

    portals = raw.get("portals")
    if portals not in _VALID_PORTAL_STATES:
        raise ValueError(
            f"Invalid portals state for probe {probe_id!r}: {portals!r} "
            "(expected 'closed', 'open' or 'default')."
        )

    return SightProbe(
        id=probe_id,
        case=case_id,
        kind="sight",
        start=start,
        end=end,
        expected=expected,
        portals=portals,
        note=note,
    )


_PROBE_PARSERS: dict[str, Callable[[dict[str, Any], str, str, str], Probe]] = {
    "sight": _parse_sight_probe,
    "enclosure": parse_enclosure_probe,
    "portal": parse_portal_probe,
    "visibility": parse_visibility_probe,
}


def validate_probes(data: Any) -> ProbeSet:
    """Validate raw JSON probe data and return a typed ProbeSet."""
    if not isinstance(data, dict):
        raise ProbeError("Invalid probe file: expected a JSON object.")

    version = data.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version != PROBE_VERSION:
        raise ProbeError(
            f"Unsupported or missing probe version: {version!r} (expected {PROBE_VERSION})."
        )

    raw_probes = data.get("probes")
    if not isinstance(raw_probes, list):
        raise ProbeError("Invalid probe file: 'probes' must be a list.")

    seen_ids: set[str] = set()
    seen_fog_slugs: dict[tuple[str, str], str] = {}
    parsed: list[Probe] = []
    for idx, entry in enumerate(raw_probes):
        if not isinstance(entry, dict):
            raise ProbeError(f"Invalid probe entry at index {idx}: expected an object.")
        probe_id = entry.get("id")
        if not isinstance(probe_id, str) or not probe_id.strip():
            raise ProbeError(f"Invalid probe id at index {idx}: must be a non-empty string.")
        if probe_id in seen_ids:
            raise ProbeError(f"Duplicate probe id: {probe_id!r}.")
        seen_ids.add(probe_id)

        case_id = entry.get("case")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ProbeError(f"Invalid case for probe {probe_id!r}: must be a non-empty string.")

        note = entry.get("note", "")
        if not isinstance(note, str):
            raise ProbeError(f"Invalid note for probe {probe_id!r}: must be a string.")

        kind = entry.get("kind")
        parser = _PROBE_PARSERS.get(kind) if isinstance(kind, str) else None
        if parser is None:
            raise ProbeError(f"Unsupported probe kind for {probe_id!r}: {kind!r}.")
        try:
            probe = parser(entry, probe_id, case_id, note)
        except ValueError as err:
            raise ProbeError(str(err)) from err

        if isinstance(probe, VisibilityProbe):
            slug = fog_viewpoint_slug(probe_id)
            slug_key = (case_id, slug.lower())
            if slug_key in seen_fog_slugs:
                raise ProbeError(
                    f"Normalized fog folder collision in case {case_id!r}: "
                    f"{seen_fog_slugs[slug_key]!r} and {probe_id!r} both map to {slug!r}."
                )
            seen_fog_slugs[slug_key] = probe_id
        parsed.append(probe)

    return ProbeSet(version=version, probes=tuple(parsed))


def load_probes(path: Path) -> ProbeSet:
    """Load and validate a reviewed probe definition file from disk."""
    try:
        raw = json.loads(path.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError) as err:
        raise ProbeError(f"Failed to read probe file {path}: {err}") from err
    return validate_probes(raw)


def _closest_segment_pair(p: Point, q: Point, a: Point, b: Point) -> tuple[float, Point, Point]:
    """Return (distance, point_on_pq, point_on_ab) for two non-intersecting segments."""
    candidates: list[tuple[Point, Point]] = [
        (p, _project_point_to_segment(p, a, b)),
        (q, _project_point_to_segment(q, a, b)),
        (_project_point_to_segment(a, p, q), a),
        (_project_point_to_segment(b, p, q), b),
    ]
    best_dist = math.inf
    best_pq = p
    best_ab = a
    for pt_pq, pt_ab in candidates:
        dist = math.dist(pt_pq, pt_ab)
        if dist < best_dist:
            best_dist = dist
            best_pq = pt_pq
            best_ab = pt_ab
    return (best_dist, best_pq, best_ab)


def _evaluate_sight_probe(
    probe: SightProbe,
    structural_walls: list[list[Point]],
    portals: list[dict[str, Any]],
) -> dict[str, Any]:
    segments = collect_blocking_segments(structural_walls, portals, probe.portals)
    hits: list[tuple[float, Point]] = []
    for a, b in segments:
        hit = _segment_intersection(probe.start, probe.end, a, b)
        if hit is not None:
            hits.append(hit)

    hits.sort(key=lambda item: item[0])
    unique_hits: list[list[float]] = []
    for _, pt in hits:
        if not unique_hits or math.dist((unique_hits[-1][0], unique_hits[-1][1]), pt) > 1e-6:
            unique_hits.append([pt[0], pt[1]])

    actual: SightExpected = "blocked" if unique_hits else "clear"
    passed = actual == probe.expected

    evidence: dict[str, Any] = {
        "intersections": unique_hits,
        "first_intersection": unique_hits[0] if unique_hits else None,
        "nearest_blocker_distance": None,
        "nearest_blocker_point": None,
        "sight_point": None,
        "gap_width": None,
        "gap_endpoints": None,
    }

    if not unique_hits and segments:
        rx = probe.end[0] - probe.start[0]
        ry = probe.end[1] - probe.start[1]
        best_dist = math.inf
        best_sight: Point | None = None
        best_blocker: Point | None = None
        left_best: tuple[float, Point] | None = None
        right_best: tuple[float, Point] | None = None
        for a, b in segments:
            dist, pt_pq, pt_ab = _closest_segment_pair(probe.start, probe.end, a, b)
            if dist < best_dist:
                best_dist = dist
                best_sight = pt_pq
                best_blocker = pt_ab
            side = _cross(rx, ry, pt_ab[0] - probe.start[0], pt_ab[1] - probe.start[1])
            if side > 0:
                if left_best is None or dist < left_best[0]:
                    left_best = (dist, pt_ab)
            elif side < 0:
                if right_best is None or dist < right_best[0]:
                    right_best = (dist, pt_ab)

        evidence["nearest_blocker_distance"] = best_dist
        if best_blocker is not None:
            evidence["nearest_blocker_point"] = [best_blocker[0], best_blocker[1]]
        if best_sight is not None:
            evidence["sight_point"] = [best_sight[0], best_sight[1]]
        if left_best is not None and right_best is not None:
            l_pt, r_pt = left_best[1], right_best[1]
            evidence["gap_width"] = math.dist(l_pt, r_pt)
            evidence["gap_endpoints"] = [[l_pt[0], l_pt[1]], [r_pt[0], r_pt[1]]]

    if passed:
        summary = f"sight {actual} as expected"
    elif probe.expected == "blocked":
        if evidence["gap_width"] is not None:
            summary = (
                "sight leak: expected blocked, line is clear "
                f"(gap {evidence['gap_width']:.3f} grid)"
            )
        elif evidence["nearest_blocker_distance"] is not None:
            summary = (
                "sight leak: expected blocked, line is clear "
                f"(nearest wall {evidence['nearest_blocker_distance']:.3f} grid)"
            )
        else:
            summary = "sight leak: expected blocked, line is clear (no blocking segments)"
    else:
        first = unique_hits[0]
        summary = f"obstructed sight: expected clear, blocked at ({first[0]:.2f}, {first[1]:.2f})"

    return {
        **probe.definition_dict(),
        "actual": actual,
        "passed": passed,
        "summary": summary,
        "evidence": evidence,
    }


_PROBE_EVALUATORS: dict[
    str, Callable[[Any, list[list[Point]], list[dict[str, Any]]], dict[str, Any]]
] = {
    "sight": _evaluate_sight_probe,
    "enclosure": evaluate_enclosure_probe,
    "portal": evaluate_portal_probe,
    "visibility": evaluate_visibility_probe,
}


def evaluate_probes(
    probes: list[Probe],
    *,
    structural_walls: list[list[Point]],
    portals: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Evaluate all probes for one case against structural walls and portal bounds."""
    results: list[dict[str, Any]] = []
    for probe in probes:
        evaluator = _PROBE_EVALUATORS.get(probe.kind)
        if evaluator is None:
            raise ProbeError(f"Unsupported probe kind: {probe.kind!r}.")
        results.append(evaluator(probe, structural_walls, portals))
    return results


_RESULT_ONLY_KEYS = frozenset({"actual", "passed", "summary", "evidence"})


def _index_probe_results(raw: Any, label: str) -> dict[str, dict[str, Any]]:
    if raw is None:
        return {}
    if not isinstance(raw, list):
        raise ProbeError(f"Invalid probes list in {label}: expected a list.")
    indexed: dict[str, dict[str, Any]] = {}
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ProbeError(f"Invalid probe result at index {idx} in {label}.")
        probe_id = entry.get("id")
        if not isinstance(probe_id, str) or not probe_id:
            raise ProbeError(f"Missing probe id at index {idx} in {label}.")
        if probe_id in indexed:
            raise ProbeError(f"Duplicate probe result {probe_id!r} in {label}.")
        if not isinstance(entry.get("passed"), bool):
            raise ProbeError(f"Invalid 'passed' flag for probe {probe_id!r} in {label}.")
        indexed[probe_id] = entry
    return indexed


def _probe_signature(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if k not in _RESULT_ONLY_KEYS}


def _endpoint_point(ep: Any) -> Point | None:
    if not isinstance(ep, dict):
        return None
    pt = ep.get("point")
    if isinstance(pt, (list, tuple)) and len(pt) == 2:
        try:
            x, y = float(pt[0]), float(pt[1])
        except (TypeError, ValueError):
            return None
        if math.isfinite(x) and math.isfinite(y):
            return (x, y)
    return None


def _match_portal_endpoints(
    old_endpoints: list[Any],
    new_endpoints: list[Any],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Pair physical portal endpoints by minimum distance, independent of bounds order."""
    old_valid = [(ep, pt) for ep in old_endpoints if (pt := _endpoint_point(ep)) is not None]
    new_valid = [(ep, pt) for ep in new_endpoints if (pt := _endpoint_point(ep)) is not None]
    if not old_valid or not new_valid:
        return []

    if len(old_valid) == len(new_valid) <= 8:
        n = len(old_valid)
        best_perm = min(
            itertools.permutations(range(n)),
            key=lambda perm: (
                round(sum(math.dist(old_valid[i][1], new_valid[perm[i]][1]) for i in range(n)), 9),
                sum(
                    bool(old_valid[i][0].get("connected"))
                    != bool(new_valid[perm[i]][0].get("connected"))
                    for i in range(n)
                ),
            ),
        )
        return [(old_valid[i][0], new_valid[best_perm[i]][0]) for i in range(n)]

    candidates = sorted(
        (
            round(math.dist(o_pt, n_pt), 9),
            int(bool(o_ep.get("connected")) != bool(n_ep.get("connected"))),
            oi,
            ni,
        )
        for oi, (o_ep, o_pt) in enumerate(old_valid)
        for ni, (n_ep, n_pt) in enumerate(new_valid)
    )
    used_old: set[int] = set()
    used_new: set[int] = set()
    matched: list[tuple[int, dict[str, Any], dict[str, Any]]] = []
    for _, _, oi, ni in candidates:
        if oi in used_old or ni in used_new:
            continue
        used_old.add(oi)
        used_new.add(ni)
        matched.append((oi, old_valid[oi][0], new_valid[ni][0]))
    matched.sort(key=lambda item: item[0])
    return [(o_ep, n_ep) for _, o_ep, n_ep in matched]


def _probe_subcheck_new_failures(old_entry: dict[str, Any], new_entry: dict[str, Any]) -> list[str]:
    """Return newly failed independent subchecks for visibility and portal probes."""
    kind = new_entry.get("kind")
    old_ev = old_entry.get("evidence") or {}
    new_ev = new_entry.get("evidence") or {}
    failures: list[str] = []

    if kind == "visibility":
        if old_ev.get("face_passed") is True and new_ev.get("face_passed") is False:
            failures.append("face visibility below minimum")
        old_beyond = old_ev.get("beyond_results") or []
        new_beyond = new_ev.get("beyond_results") or []
        per_point_leaks: list[str] = []
        for idx, (o_pt, n_pt) in enumerate(zip(old_beyond, new_beyond, strict=False)):
            if o_pt.get("hidden") is True and n_pt.get("hidden") is False:
                per_point_leaks.append(f"beyond[{idx}] {n_pt.get('point')} leaked")
        if per_point_leaks:
            failures.extend(per_point_leaks)
        elif old_ev.get("beyond_passed") is True and new_ev.get("beyond_passed") is False:
            failures.append("beyond-wall leak")
    elif kind == "portal":
        old_present = old_ev.get("portal_present")
        new_present = new_ev.get("portal_present")
        if old_present is True and new_present is False:
            failures.append("portal missing")
        if (old_ev.get("closed") or {}).get("passed") is True and (new_ev.get("closed") or {}).get(
            "passed"
        ) is False:
            failures.append("closed crossing clear")
        if (old_ev.get("open") or {}).get("passed") is True and (new_ev.get("open") or {}).get(
            "passed"
        ) is False:
            failures.append("open crossing blocked")
        if old_present is True and new_present is True:
            old_endpoints = old_ev.get("endpoints") or []
            new_endpoints = new_ev.get("endpoints") or []
            per_endpoint_failures: list[str] = []
            for o_ep, n_ep in _match_portal_endpoints(old_endpoints, new_endpoints):
                if o_ep.get("connected") is True and n_ep.get("connected") is False:
                    per_endpoint_failures.append(f"endpoint {n_ep.get('point')} detached")
            if per_endpoint_failures:
                failures.extend(per_endpoint_failures)
            else:
                old_failed = len(old_ev.get("failed_endpoints") or [])
                new_failed = len(new_ev.get("failed_endpoints") or [])
                if new_failed > old_failed:
                    failures.append(f"detached endpoints {old_failed} -> {new_failed}")
    return failures


def compare_probe_lists(
    old_raw: Any,
    new_raw: Any,
    *,
    context: str,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Compare probe results by ID; reject missing results or mismatched probe definitions."""
    old_map = _index_probe_results(old_raw, f"reference {context}")
    new_map = _index_probe_results(new_raw, f"candidate {context}")

    missing_in_new = [pid for pid in old_map if pid not in new_map]
    if missing_in_new:
        raise ProbeError(
            f"Missing required probe result(s) in candidate {context}: {', '.join(missing_in_new)}."
        )
    missing_in_old = [pid for pid in new_map if pid not in old_map]
    if missing_in_old:
        raise ProbeError(
            f"Reference {context} is missing probe result(s): {', '.join(missing_in_old)}."
        )

    compared: list[dict[str, Any]] = []
    counts = {"regressed": 0, "fixed": 0, "existing_failure": 0, "pass": 0}
    for pid, old_entry in old_map.items():
        new_entry = new_map[pid]
        if _probe_signature(old_entry) != _probe_signature(new_entry):
            raise ProbeError(
                f"Incompatible probe definition for {pid!r} in {context}: "
                "reference and candidate definitions differ."
            )
        old_passed = bool(old_entry["passed"])
        new_passed = bool(new_entry["passed"])
        new_failures = _probe_subcheck_new_failures(old_entry, new_entry)
        if old_passed and new_passed:
            verdict = "pass"
        elif old_passed and not new_passed:
            verdict = "regressed"
        elif not old_passed and new_passed:
            verdict = "fixed"
        elif new_failures:
            verdict = "regressed"
        else:
            verdict = "existing_failure"
        counts[verdict] += 1

        compared.append(
            {
                **_probe_signature(new_entry),
                "old": {
                    "passed": old_passed,
                    "actual": old_entry.get("actual"),
                    "summary": old_entry.get("summary"),
                    "evidence": old_entry.get("evidence"),
                },
                "new": {
                    "passed": new_passed,
                    "actual": new_entry.get("actual"),
                    "summary": new_entry.get("summary"),
                    "evidence": new_entry.get("evidence"),
                },
                "verdict": verdict,
                "new_failures": new_failures,
            }
        )
    return compared, counts


def format_probe_report_lines(probes: list[dict[str, Any]], *, indent: str = "      ") -> list[str]:
    """Format gameplay probe results for a single strategy in a non-comparison report."""
    if not probes:
        return []
    passed = sum(1 for p in probes if p.get("passed"))
    failed = len(probes) - passed
    header = f"{indent}gameplay probes: {passed}/{len(probes)} passed"
    if failed:
        header += f" ({failed} failed)"
    lines = [header]
    for probe in probes:
        tag = "PASS" if probe.get("passed") else "FAIL"
        lines.append(f"{indent}  [{tag}] {probe['id']}: {probe.get('summary', '')}")
    return lines


def format_probe_comparison_lines(
    probes: list[dict[str, Any]], *, indent: str = "      "
) -> list[str]:
    """Format gameplay probe comparison verdicts separately from wall metrics."""
    if not probes:
        return []
    verdict_tags = {
        "pass": "PASS",
        "fixed": "FIXED",
        "existing_failure": "EXISTING FAILURE",
        "regressed": "REGRESSION",
    }
    lines = [f"{indent}gameplay probes ({len(probes)}):"]
    for probe in probes:
        verdict = verdict_tags.get(probe["verdict"], probe["verdict"])
        old_state = "pass" if probe["old"]["passed"] else "fail"
        new_state = "pass" if probe["new"]["passed"] else "fail"
        detail = ""
        if probe.get("kind") == "visibility" and probe["new"].get("summary"):
            detail = f" - {probe['new']['summary']}"
        elif not probe["new"]["passed"] and probe["new"].get("summary"):
            detail = f" - {probe['new']['summary']}"
        if (
            probe["verdict"] == "regressed"
            and not probe["old"]["passed"]
            and probe.get("new_failures")
        ):
            detail += f" (new: {', '.join(probe['new_failures'])})"
        lines.append(f"{indent}  {probe['id']:<24} {old_state} -> {new_state} [{verdict}]{detail}")
    return lines
