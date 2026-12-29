"""Benchmark scoring: run the production detectors on the local benchmark maps and score each
draft against its answer key. Windows-only dev tool; the benchmark art is git-ignored.

All geometry is in grid units. Grid choices are reported separately; draft detection runs
on the answer key's grid, as if the GM had already confirmed it.
"""

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, get_args

import numpy as np
from PIL import Image

from map_to_uvtt.detection import (
    WallDraft,
    WallStrategy,
    detect_draft,
    detect_grid,
    detect_lights,
)
from scripts.benchmark.compare import (
    METRIC_SPECS,
    ComparisonError,
    compare_reports,
    format_comparison,
    validate_case_inputs,
    validate_reference_report,
)
from scripts.benchmark.exceptions import (
    ExceptionError,
    load_exceptions,
    reference_report_fingerprint,
    validate_exceptions,
)
from scripts.benchmark.probes import (
    PROBE_VERSION,
    Probe,
    ProbeError,
    ProbeSet,
    empty_probe_set,
    evaluate_probes,
    format_probe_report_lines,
    load_probes,
)
from scripts.benchmark.render import (
    format_fog_report_lines,
    render_case_fog_previews,
    render_case_overlays,
)
from scripts.benchmark.visibility import VisibilityProbe

Image.MAX_IMAGE_PIXELS = None

# >= 0.12 grid (the Foundry placement offset in the Zeitgeist keys), loose enough for thick walls
WALL_TOL = 0.3
PORTAL_TOL = 0.75
LIGHT_TOL = 1.0

REPORT_VERSION = 1
GEOMETRY_VERSION = 1

_DEFAULT_BENCHMARK_DIR = Path(__file__).parents[2] / "benchmark"
_DEFAULT_PROBES_PATH = Path(__file__).parents[2] / "probes" / "probes.json"

Point = tuple[float, float]


@dataclass
class Case:
    id: str
    group: str  # "core", "extra" or "generator"
    image: str  # relative to the benchmark folder; the *-doors.webp for the Zeitgeist maps
    key: str  # answer-key .uvtt / .dd2vtt, relative to the benchmark folder


CASES = [
    Case(
        "01-weeping-crypt",
        "core",
        "core/01-dungeon-weeping-crypt/01-Weeping-Crypt_gridless_70px.jpg",
        "core/01-dungeon-weeping-crypt/01-Weeping-Crypt_50px.dd2vtt",
    ),
    Case(
        "02-sixth-facet",
        "core",
        "core/02-painted-interior-sixth-facet/shestaya-gran-club-2d-doors.webp",
        "core/02-painted-interior-sixth-facet/answer-key.uvtt",
    ),
    Case(
        "03-hollow-deeps",
        "core",
        "core/03-cave-hollow-deeps/18-Hollow-Deeps_gridless_70px.jpg",
        "core/03-cave-hollow-deeps/18-Hollow-Deeps_50px.dd2vtt",
    ),
    Case(
        "04-lake-tower",
        "core",
        "core/04-outdoor-lake-tower/lake-tower-2d-ground-doors.webp",
        "core/04-outdoor-lake-tower/answer-key.uvtt",
    ),
    Case(
        "05-bone-crypt",
        "core",
        "core/05-pixel-art-bone-crypt/05-bone-crypt_26x20_70px.png",
        "core/05-pixel-art-bone-crypt/05-bone-crypt_26x20.dd2vtt",
    ),
    Case(
        "x-guard-room",
        "extra",
        "extra/pixel-art-guard-room/01-guard-room_20x15_70px.png",
        "extra/pixel-art-guard-room/01-guard-room_20x15.dd2vtt",
    ),
    Case(
        "g-candlelit-undercroft",
        "generator",
        "generator/01-candlelit-undercroft/candlelit-undercroft_dungeon-medium-70506_gm_70px.png",
        "generator/01-candlelit-undercroft/candlelit-undercroft_dungeon-medium-70506.dd2vtt",
    ),
]


def _sample(lines: list[list[Point]], step: float = 0.1) -> np.ndarray:
    chunks = []
    for line in lines:
        for a, b in zip(line, line[1:], strict=False):
            n = max(1, int(math.dist(a, b) / step))
            t = np.linspace(0, 1, n + 1)[:, None]
            chunks.append(np.asarray(a) + (np.asarray(b) - np.asarray(a)) * t)
    return np.concatenate(chunks) if chunks else np.empty((0, 2))


def _length(lines: list[list[Point]]) -> float:
    return sum(math.dist(a, b) for line in lines for a, b in zip(line, line[1:], strict=False))


def _near(points: np.ndarray, lines: list[list[Point]], tol: float) -> np.ndarray:
    """Whether each point lies within tol of any segment of the polylines."""
    segs = [(a, b) for line in lines for a, b in zip(line, line[1:], strict=False)]
    if not segs or not len(points):
        return np.zeros(len(points), dtype=bool)
    a = np.asarray([s[0] for s in segs], dtype=np.float64)
    d = np.asarray([s[1] for s in segs], dtype=np.float64) - a
    ax, ay = a[:, 0], a[:, 1]
    dx, dy = d[:, 0], d[:, 1]
    inv_denom = 1.0 / np.maximum(dx * dx + dy * dy, 1e-12)
    tol2 = tol * tol
    near = np.zeros(len(points), dtype=bool)
    for start in range(0, len(points), 2000):
        chunk = points[start : start + 2000]
        px = chunk[:, 0:1] - ax
        py = chunk[:, 1:2] - ay
        t = np.clip((px * dx + py * dy) * inv_denom, 0.0, 1.0)
        ex = px - t * dx
        ey = py - t * dy
        near[start : start + 2000] = (ex * ex + ey * ey <= tol2).any(axis=1)
    return near


def score_walls(
    draft: list[list[Point]], key: list[list[Point]], key_portals: list[dict], tol: float = WALL_TOL
) -> dict[str, Any]:
    """Length-based precision and recall. Draft walls across a key portal count as correct."""
    key_points = _sample(key)
    draft_points = _sample(draft)
    recall = float(_near(key_points, draft, tol).mean()) if len(key_points) else 0.0
    ok_zone = key + [[p["a"], p["b"]] for p in key_portals]
    precision = float(_near(draft_points, ok_zone, tol).mean()) if len(draft_points) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "draft_count": len(draft),
        "draft_length": round(_length(draft), 1),
        "key_length": round(_length(key), 1),
    }


def _match(draft: list[Point], key: list[Point], tol: float) -> dict[str, Any]:
    used: set[int] = set()
    tp = 0
    for p in draft:
        candidates = [(math.dist(p, k), i) for i, k in enumerate(key) if i not in used]
        best = min(candidates, default=None)
        if best and best[0] <= tol:
            used.add(best[1])
            tp += 1
    return {"scored": True, "tp": tp, "fp": len(draft) - tp, "fn": len(key) - tp}


def score_portals(draft: list[dict], key: list[dict]) -> dict[str, Any]:
    def centre(a: Point, b: Point) -> Point:
        return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

    return _match(
        [centre(*p["bounds"]) for p in draft], [centre(p["a"], p["b"]) for p in key], PORTAL_TOL
    )


def score_lights(draft: list[dict], key: list[Point]) -> dict[str, Any]:
    if not key:
        return {"scored": False, "fp": len(draft)}
    return _match([tuple(light["position"]) for light in draft], key, LIGHT_TOL)


def _near_misses(draft: WallDraft) -> int:
    """Count dangling ends, not pairs. A portal end is an intentional gap."""
    walls = draft.structural_walls
    portal_ends = {p for portal in draft.portals for p in portal["bounds"]}
    misses = 0
    for i, wall in enumerate(walls):
        if wall[0] == wall[-1]:
            continue
        ends = np.asarray([p for p in (wall[0], wall[-1]) if p not in portal_ends])
        others = walls[:i] + walls[i + 1 :]
        close = _near(ends, others, 0.5)
        joined = _near(ends, others, 1e-6)
        misses += int((close & ~joined).sum())
    return misses


def _max_dent(draft: WallDraft) -> float:
    """Largest sideways step off a straight wall beside a draft portal, in grid units."""
    ends = [p for portal in draft.portals for p in portal["bounds"]]
    if not ends:
        return 0.0
    worst = 0.0
    for wall in draft.structural_walls:
        if wall[0] == wall[-1]:
            wall = [wall[-2], *wall]
        for a, b, c in zip(wall, wall[1:], wall[2:], strict=False):
            dx, dy = b[0] - a[0], b[1] - a[1]
            sx, sy = c[0] - b[0], c[1] - b[1]
            cross = abs(dx * sy - dy * sx)
            if cross > dx * sx + dy * sy:  # A turn over 45 degrees is a corner.
                continue
            for anchor, tip in ((a, c), (c, a)):
                # Extend a straight run of at least half a grid across a short adjoining step.
                length = math.dist(anchor, b)
                if length >= 0.5 and math.dist(b, tip) <= 0.5:
                    if any(math.dist(tip, end) <= 0.5 for end in ends):
                        worst = max(worst, cross / length)
    return worst


def _load_key(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf8"))
    size = raw["resolution"]["map_size"]
    structural = [
        [(p["x"], p["y"]) for p in line] for line in raw.get("line_of_sight", []) if len(line) >= 2
    ]
    outlines = [
        [(p["x"], p["y"]) for p in line]
        for line in raw.get("objects_line_of_sight", [])
        if len(line) >= 2
    ]
    return {
        "size": (size["x"], size["y"]),
        "walls": structural + outlines,
        "structural_walls": structural,
        "object_outlines": outlines,
        "portals": [
            {
                "a": (p["bounds"][0]["x"], p["bounds"][0]["y"]),
                "b": (p["bounds"][1]["x"], p["bounds"][1]["y"]),
                "closed": bool(p.get("closed", True)),
            }
            for p in raw.get("portals", [])
        ],
        "lights": [(light["position"]["x"], light["position"]["y"]) for light in raw["lights"]]
        if "lights" in raw
        else [],
    }


def _score_draft(
    draft: WallDraft, key: dict[str, Any], probes: list[Probe] | None = None
) -> dict[str, Any]:
    structural, outlines = draft.structural_walls, draft.object_outlines
    return {
        "walls": score_walls(structural + outlines, key["walls"], key["portals"]),
        "structural_walls": score_walls(structural, key["walls"], key["portals"]),
        "object_outlines": score_walls(outlines, key["walls"], key["portals"]),
        "portals": score_portals(draft.portals, key["portals"]),
        "max_dent": _max_dent(draft),
        "near_misses": _near_misses(draft),
        "probes": evaluate_probes(probes or [], structural_walls=structural, portals=draft.portals),
    }


@dataclass
class _CaseEvaluation:
    case: Case
    result: dict[str, Any]
    image_path: Path | None = None
    key_path: Path | None = None
    rgb: np.ndarray | None = None
    key: dict[str, Any] | None = None
    ppg: float | None = None
    drafts: dict[str, WallDraft] | None = None
    lights: list[dict[str, Any]] | None = None
    key_probes: list[dict[str, Any]] | None = None


def _evaluate_case(root: Path, case: Case, probe_set: ProbeSet | None = None) -> _CaseEvaluation:
    image_path, key_path = root / case.image, root / case.key
    if not image_path.is_file() or not key_path.is_file():
        return _CaseEvaluation(
            case, {"id": case.id, "group": case.group, "skipped": "files not found"}
        )
    key = _load_key(key_path)
    with Image.open(image_path) as image:
        top, runners_up = detect_grid(image, image_path.name)
        rgb = np.asarray(image.convert("RGB"))
    # The battlemat and the image embedded in its answer key may differ in resolution.
    ppg = rgb.shape[1] / key["size"][0]
    draft_list = [detect_draft(rgb, ppg, strategy) for strategy in get_args(WallStrategy)]
    auto = draft_list[0].auto_strategy
    drafts = {draft.strategy_used: draft for draft in draft_list}
    case_probes = probe_set.for_case(case.id) if probe_set is not None else []
    strategies = {name: _score_draft(draft, key, case_probes) for name, draft in drafts.items()}
    key_probes = evaluate_probes(
        case_probes, structural_walls=key["structural_walls"], portals=key["portals"]
    )
    lights = detect_lights(rgb, ppg)
    result = {
        "id": case.id,
        "group": case.group,
        "grid": {
            "top": top,
            "runners_up": runners_up,
            "answer_key": ppg,
            "key_offered": ppg == top or ppg in runners_up,
        },
        "auto_strategy": auto,
        "strategies": strategies,
        "walls": strategies[auto]["walls"],
        "portals": strategies[auto]["portals"],
        "probes": strategies[auto]["probes"],
        "key_portals": len(key["portals"]),
        "lights": score_lights(lights, key["lights"]),
    }
    return _CaseEvaluation(
        case=case,
        result=result,
        image_path=image_path,
        key_path=key_path,
        rgb=rgb,
        key=key,
        ppg=ppg,
        drafts=drafts,
        lights=lights,
        key_probes=key_probes,
    )


def run_case(root: Path, case: Case) -> dict[str, Any]:
    return _evaluate_case(root, case).result


def select_cases(selectors: list[str] | None, cases: list[Case] = CASES) -> list[Case]:
    """Resolve full case IDs or unique numeric prefixes; reject unknown or ambiguous selectors."""
    if not selectors:
        return list(cases)
    selected: list[Case] = []
    seen: set[str] = set()
    for selector in selectors:
        exact = [c for c in cases if c.id == selector]
        if exact:
            matches = exact
        elif selector.isdigit():
            matches = [c for c in cases if c.id.startswith(selector)]
        else:
            matches = []
        if not matches:
            raise ValueError(f"Unknown case selector: {selector!r}")
        if len(matches) > 1:
            ids = ", ".join(c.id for c in matches)
            raise ValueError(f"Ambiguous case selector {selector!r}: matches {ids}")
        case = matches[0]
        if case.id not in seen:
            seen.add(case.id)
            selected.append(case)
    return selected


def run_benchmark(root: Path, cases: list[Case] | None = None) -> list[dict[str, Any]]:
    return [run_case(root, case) for case in (CASES if cases is None else cases)]


def _wall_score(score: dict[str, Any]) -> str:
    return f"F1 {score['f1']:.3f} (P {score['precision']:.3f} R {score['recall']:.3f})"


def _layer(score: dict[str, Any]) -> str:
    return f"{score['draft_count']} ({score['draft_length']:.1f} grid) {_wall_score(score)}"


def _row(result: dict[str, Any]) -> str:
    if "skipped" in result:
        return f"  {result['id']:<26} skipped: {result['skipped']}"
    walls, portals, lights = result["walls"], result["portals"], result["lights"]
    if lights["scored"]:
        light_text = f"{lights['tp']}/{lights['tp'] + lights['fn']}, {lights['fp']} extra"
    else:
        light_text = f"not scored ({lights['fp']} detected)"
    summary = (
        f"  {result['id']:<26} wall F1 {walls['f1']:.2f} (P {walls['precision']:.2f}"
        f" R {walls['recall']:.2f}) | portals {portals['tp']}/{result['key_portals']},"
        f" {portals['fp']} extra | lights {light_text}"
    )
    grid = result["grid"]
    runners = ", ".join(map(str, grid["runners_up"])) or "none"
    offered = "offered" if grid["key_offered"] else "not offered"
    rows = [
        summary,
        f"    grid (px) top {grid['top'] or 'none'}, runners-up {runners}"
        f" | answer key {grid['answer_key']:g}: {offered}",
    ]
    for strategy, scores in result["strategies"].items():
        mark = " (auto)" if strategy == result["auto_strategy"] else ""
        portals = scores["portals"]
        rows.append(
            f"    {strategy}{mark}: wall {_wall_score(scores['walls'])}"
            f" | portals {portals['tp']} matched, {portals['fn']} missed, {portals['fp']} extra"
            f" | max dent {scores['max_dent']:.3f} grid"
            f" | near-miss ends {scores['near_misses']}"
        )
        rows.append(
            f"      structural {_layer(scores['structural_walls'])}"
            f" | object outlines {_layer(scores['object_outlines'])}"
        )
        rows.extend(format_probe_report_lines(scores.get("probes", [])))
    return "\n".join(rows)


def format_report(results: list[dict[str, Any]], *, focused: bool = False) -> str:
    sections = [
        ("Core maps", [r for r in results if r["group"] == "core"]),
        ("Extra maps", [r for r in results if r["group"] == "extra"]),
        ("Generator maps (scored separately)", [r for r in results if r["group"] == "generator"]),
    ]
    lines = [f"Wall tolerance {WALL_TOL} grid, portals {PORTAL_TOL}, lights {LIGHT_TOL}"]
    if focused:
        ids = ", ".join(r["id"] for r in results)
        lines.append(f"Focused run ({len(results)} case(s): {ids}) - not a full-suite pass")
    for title, rows in sections:
        if rows:
            lines += ["", title, *(_row(r) for r in rows)]
    return "\n".join(lines)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_revision() -> str:
    repo = Path(__file__).parents[2]
    git_env = _clean_git_env()
    try:
        out = subprocess.check_output(
            ["git", "status", "--porcelain=v2", "--branch"],
            cwd=repo,
            env=git_env,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    sha = ""
    dirty = False
    for line in out.splitlines():
        if line.startswith("# branch.oid "):
            sha = line.removeprefix("# branch.oid ").strip()
        elif not line.startswith("#") and line:
            dirty = True
    if not sha or sha == "(initial)":
        return "unknown"
    return f"{sha}+dirty" if dirty else sha


def _serialize_lines(lines: list[list[Point]]) -> list[list[list[float]]]:
    return [[[float(x), float(y)] for x, y in line] for line in lines]


def _serialize_portal(portal: dict[str, Any]) -> dict[str, Any]:
    out = dict(portal)
    out["bounds"] = [[float(p[0]), float(p[1])] for p in portal["bounds"]]
    return out


def _confirmed_grid_info(ev: _CaseEvaluation) -> dict[str, Any]:
    assert ev.rgb is not None and ev.key is not None and ev.ppg is not None
    height, width = ev.rgb.shape[:2]
    return {
        "pixels_per_grid": float(ev.ppg),
        "map_size": {"x": ev.key["size"][0], "y": ev.key["size"][1]},
        "image_size": {"width": int(width), "height": int(height)},
    }


def _build_geometry_payload(ev: _CaseEvaluation) -> dict[str, Any]:
    assert ev.key is not None and ev.drafts is not None and ev.lights is not None
    return {
        "version": GEOMETRY_VERSION,
        "case_id": ev.case.id,
        "group": ev.case.group,
        "confirmed_grid": _confirmed_grid_info(ev),
        "auto_strategy": ev.result["auto_strategy"],
        "key": {
            "size": [ev.key["size"][0], ev.key["size"][1]],
            "structural_walls": _serialize_lines(ev.key["structural_walls"]),
            "object_outlines": _serialize_lines(ev.key["object_outlines"]),
            "portals": [
                {
                    "bounds": [
                        [float(p["a"][0]), float(p["a"][1])],
                        [float(p["b"][0]), float(p["b"][1])],
                    ],
                    "closed": bool(p.get("closed", True)),
                }
                for p in ev.key["portals"]
            ],
            "lights": [{"position": [float(x), float(y)]} for x, y in ev.key["lights"]],
            "probes": list(ev.key_probes or []),
        },
        "lights": ev.lights,
        "strategies": {
            name: {
                "structural_walls": _serialize_lines(draft.structural_walls),
                "editor_walls": _serialize_lines(draft.editor_walls),
                "object_outlines": _serialize_lines(draft.object_outlines),
                "portals": [_serialize_portal(p) for p in draft.portals],
                "probes": list(ev.result["strategies"][name].get("probes", [])),
            }
            for name, draft in ev.drafts.items()
        },
    }


def load_report(path: Path) -> dict[str, Any]:
    report_path = path / "report.json" if path.is_dir() else path
    data = json.loads(report_path.read_text(encoding="utf8"))
    if not isinstance(data, dict) or data.get("version") != REPORT_VERSION:
        version = data.get("version") if isinstance(data, dict) else type(data).__name__
        raise ValueError(f"Unsupported report version: {version!r}")
    return data


def load_geometry(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(data, dict) or data.get("version") != GEOMETRY_VERSION:
        version = data.get("version") if isinstance(data, dict) else type(data).__name__
        raise ValueError(f"Unsupported geometry version: {version!r}")
    return data


def _build_report_payload(
    evaluations: list[_CaseEvaluation],
    *,
    selectors: list[str] | None,
    artifacts_by_case: dict[str, dict[str, Any]] | None = None,
    revision: str | None = None,
) -> dict[str, Any]:
    report_cases: list[dict[str, Any]] = []
    for ev in evaluations:
        if "skipped" in ev.result:
            report_cases.append(dict(ev.result))
            continue
        assert ev.image_path is not None and ev.key_path is not None and ev.rgb is not None
        entry: dict[str, Any] = {
            **ev.result,
            "input_path": ev.case.image,
            "key_path": ev.case.key,
            "fingerprints": {
                "input_sha256": _sha256(ev.image_path),
                "key_sha256": _sha256(ev.key_path),
            },
            "confirmed_grid": _confirmed_grid_info(ev),
        }
        if artifacts_by_case is not None and ev.case.id in artifacts_by_case:
            entry["artifacts"] = artifacts_by_case[ev.case.id]
        report_cases.append(entry)
    return {
        "version": REPORT_VERSION,
        "revision": _git_revision() if revision is None else revision,
        "scope": "focused" if selectors else "full",
        "selectors": list(selectors or []),
        "case_ids": [ev.case.id for ev in evaluations],
        "tolerances": {"wall": WALL_TOL, "portal": PORTAL_TOL, "light": LIGHT_TOL},
        "probe_version": PROBE_VERSION,
        "cases": report_cases,
    }


def _write_render_bundle(
    render_dir: Path,
    evaluations: list[_CaseEvaluation],
    *,
    selectors: list[str] | None,
    fog: bool = False,
    probe_set: ProbeSet | None = None,
    revision: str | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    render_dir.mkdir(parents=True, exist_ok=True)
    artifacts_by_case: dict[str, dict[str, Any]] = {}
    fog_by_case: dict[str, dict[str, Any]] = {}
    for ev in evaluations:
        if "skipped" in ev.result:
            continue
        assert ev.image_path is not None and ev.key_path is not None and ev.rgb is not None
        case_dir = render_dir / ev.case.id
        case_dir.mkdir(parents=True, exist_ok=True)
        geometry = _build_geometry_payload(ev)
        (case_dir / "geometry.json").write_text(
            json.dumps(geometry, indent=2) + "\n", encoding="utf8"
        )
        render_case_overlays(case_dir, ev.rgb, geometry)
        case_artifacts: dict[str, Any] = {
            "geometry": f"{ev.case.id}/geometry.json",
            "input": f"{ev.case.id}/input.png",
            "key": f"{ev.case.id}/key.png",
            "floor-boundary": f"{ev.case.id}/floor-boundary.png",
            "paired-edges": f"{ev.case.id}/paired-edges.png",
        }
        if fog:
            vis_probes = [
                p
                for p in (probe_set.for_case(ev.case.id) if probe_set is not None else [])
                if isinstance(p, VisibilityProbe)
            ]
            fog_info = render_case_fog_previews(case_dir, ev.rgb, geometry, vis_probes)
            case_artifacts["fog"] = fog_info
            fog_by_case[ev.case.id] = fog_info
        artifacts_by_case[ev.case.id] = case_artifacts
    report = _build_report_payload(
        evaluations, selectors=selectors, artifacts_by_case=artifacts_by_case, revision=revision
    )
    (render_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    return report, fog_by_case


def _warn_missing_viewpoints(fog_by_case: dict[str, dict[str, Any]]) -> None:
    for case_id, info in fog_by_case.items():
        if info.get("status") == "missing_viewpoints":
            print(
                f"fog: missing viewpoints for {case_id} (no visibility probes configured)",
                file=sys.stderr,
            )


def _is_strictly_inside(child: Path, parent: Path) -> bool:
    try:
        rel = child.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return rel != Path(".")


def _nearest_existing_dir(path: Path) -> Path:
    current = path
    while not current.exists():
        parent = current.parent
        if parent == current:
            break
        current = parent
    return current if current.is_dir() else current.parent


def _clean_git_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}


def _has_git_ancestor(path: Path) -> bool:
    return any((parent / ".git").exists() for parent in (path, *path.parents))


def _git_repo_root(path: Path) -> Path | None:
    anchor = _nearest_existing_dir(path)
    if not _has_git_ancestor(anchor):
        return None
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=anchor,
            env=_clean_git_env(),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(out).resolve() if out else None


def _check_git_ignored_dir(candidate: Path, display_path: Path) -> None:
    repo_root = _git_repo_root(candidate)
    if repo_root is None:
        return
    try:
        rel_str = os.path.relpath(candidate, repo_root)
    except ValueError:
        return
    rel = Path(rel_str)
    if rel == Path(".") or (rel.parts and rel.parts[0] == ".."):
        return
    rel_posix = rel.as_posix()
    git_env = _clean_git_env()
    probes = (rel_posix, f"{rel_posix}/report.json")
    ignored = subprocess.run(
        ["git", "check-ignore", "-z", "--stdin"],
        cwd=repo_root,
        env=git_env,
        input="\0".join(probes) + "\0",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    matched = {item for item in ignored.stdout.split("\0") if item}
    if ignored.returncode != 0 or matched != set(probes):
        raise ValueError(
            f"Render directory inside a git repository must be git-ignored: {display_path}"
        )
    tracked = subprocess.check_output(
        ["git", "ls-files", "--", rel_posix],
        cwd=repo_root,
        env=git_env,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).strip()
    if tracked:
        raise ValueError(
            f"Render directory contains tracked git files and cannot be used: {display_path}"
        )


def _validate_render_dir(render_dir: Path, benchmark_root: Path) -> Path:
    absolute = Path(os.path.abspath(render_dir))
    resolved = render_dir.resolve()
    allowed_roots = (benchmark_root, _DEFAULT_BENCHMARK_DIR)
    if not any(_is_strictly_inside(resolved, root) for root in allowed_roots):
        raise ValueError(
            "Render directory must be a subdirectory inside the ignored benchmark area "
            f"({benchmark_root.resolve()}): {render_dir}"
        )
    _check_git_ignored_dir(absolute, render_dir)
    if resolved != absolute:
        _check_git_ignored_dir(resolved, render_dir)
    if resolved.exists() and (not resolved.is_dir() or any(resolved.iterdir())):
        raise ValueError(
            f"Render directory already exists and is not empty: {render_dir}. "
            "Refusing to overwrite an existing reference."
        )
    return resolved


def _resolve_probes(probes_path: Path | None, benchmark_root: Path) -> ProbeSet:
    """Load optional gameplay probes separately from benchmark art."""
    if probes_path is not None:
        return load_probes(probes_path)
    if _DEFAULT_PROBES_PATH.is_file() and (
        benchmark_root.resolve() == _DEFAULT_BENCHMARK_DIR.resolve()
        or (benchmark_root / "manifest.md").is_file()
    ):
        return load_probes(_DEFAULT_PROBES_PATH)
    return empty_probe_set()


def _render_and_emit(
    *,
    render_dir: Path | None,
    evaluations: list[_CaseEvaluation],
    selectors: list[str] | None,
    fog: bool,
    probe_set: ProbeSet,
    as_json: bool,
    payload: dict[str, Any] | list[dict[str, Any]],
    text_body: str,
    revision: str | None = None,
) -> None:
    """Optionally write render+fog artifacts, attach fog metadata, and print JSON or text."""
    fog_by_case: dict[str, dict[str, Any]] = {}
    if render_dir is not None:
        _, fog_by_case = _write_render_bundle(
            render_dir,
            evaluations,
            selectors=selectors,
            fog=fog,
            probe_set=probe_set,
            revision=revision,
        )
    if fog and fog_by_case:
        if isinstance(payload, dict):
            payload["fog"] = fog_by_case
        else:
            for res in payload:
                if res["id"] in fog_by_case:
                    res["fog"] = fog_by_case[res["id"]]
        _warn_missing_viewpoints(fog_by_case)
    if as_json:
        print(json.dumps(payload))
    else:
        text = text_body
        if fog and fog_by_case:
            text = "\n".join([text, *format_fog_report_lines(fog_by_case)])
        print(text)


def main(argv: list[str] | None = None) -> None:
    default = os.environ.get("MAP_TO_UVTT_BENCHMARK") or _DEFAULT_BENCHMARK_DIR
    parser = argparse.ArgumentParser(description="Score detection against the benchmark set.")
    parser.add_argument("--benchmark", type=Path, default=Path(default), help="benchmark folder")
    parser.add_argument("--json", action="store_true", help="print results as JSON")
    parser.add_argument(
        "--case",
        action="append",
        dest="cases",
        help="case ID or unique numeric prefix (repeatable)",
    )
    parser.add_argument(
        "--render",
        type=Path,
        default=None,
        help="directory inside the benchmark area to save report.json, geometry and overlays",
    )
    parser.add_argument(
        "--compare",
        type=Path,
        default=None,
        help="saved reference directory (or report.json) to compare selected cases against",
    )
    parser.add_argument(
        "--exceptions",
        type=Path,
        default=None,
        help="reviewed exceptions JSON file (requires --compare)",
    )
    parser.add_argument(
        "--probes",
        type=Path,
        default=None,
        help="optional reviewed gameplay probe definition JSON file",
    )
    parser.add_argument(
        "--fog",
        action="store_true",
        help="save line-of-sight fog previews for configured viewpoints (requires --render)",
    )
    args = parser.parse_args(argv)
    if args.exceptions is not None and args.compare is None:
        print("error: --exceptions requires --compare.", file=sys.stderr)
        raise SystemExit(2)
    if args.fog and args.render is None:
        print("error: --fog requires --render.", file=sys.stderr)
        raise SystemExit(2)
    try:
        cases = select_cases(args.cases)
        render_dir = (
            _validate_render_dir(args.render, args.benchmark) if args.render is not None else None
        )
        probe_set = _resolve_probes(args.probes, args.benchmark)
    except (ValueError, ProbeError) as err:
        parser.error(str(err))
    focused = bool(args.cases)

    if args.compare is not None:
        try:
            ref_resolved = args.compare.resolve()
            if render_dir is not None and (
                render_dir == ref_resolved or _is_strictly_inside(render_dir, ref_resolved)
            ):
                raise ComparisonError(
                    f"Refusing to render candidate inside reference directory: {args.compare}"
                )
            try:
                reference_report = load_report(args.compare)
            except (OSError, json.JSONDecodeError, ValueError) as err:
                raise ComparisonError(f"Invalid reference report at {args.compare}: {err}") from err
            ref_cases = validate_reference_report(
                reference_report,
                expected_version=REPORT_VERSION,
                expected_tolerances={"wall": WALL_TOL, "portal": PORTAL_TOL, "light": LIGHT_TOL},
                expected_probe_version=probe_set.version,
                required_case_ids=[c.id for c in cases],
            )
            exceptions = None
            if args.exceptions is not None:
                exceptions = load_exceptions(args.exceptions)
                validate_exceptions(
                    exceptions,
                    reference_revision=reference_report["revision"],
                    reference_fingerprint=reference_report_fingerprint(reference_report),
                    case_ids=[c.id for c in cases],
                    metric_kinds={spec.name: spec.kind for spec in METRIC_SPECS},
                )
            for case in cases:
                image_path, key_path = args.benchmark / case.image, args.benchmark / case.key
                if not image_path.is_file() or not key_path.is_file():
                    raise ComparisonError(
                        f"Candidate case {case.id!r} is incomplete: files not found."
                    )
                key = _load_key(key_path)
                with Image.open(image_path) as image:
                    width, height = image.size
                validate_case_inputs(
                    case.id,
                    ref_cases[case.id],
                    fingerprints={
                        "input_sha256": _sha256(image_path),
                        "key_sha256": _sha256(key_path),
                    },
                    confirmed_grid={
                        "pixels_per_grid": float(width / key["size"][0]),
                        "map_size": {"x": key["size"][0], "y": key["size"][1]},
                        "image_size": {"width": int(width), "height": int(height)},
                    },
                )
            revision = _git_revision()
            evaluations = [_evaluate_case(args.benchmark, case, probe_set) for case in cases]
            candidate_report = _build_report_payload(
                evaluations, selectors=args.cases, revision=revision
            )
            comparison = compare_reports(
                reference_report,
                candidate_report,
                case_ids=[c.id for c in cases],
                reference_path=str(args.compare),
                expected_version=REPORT_VERSION,
                exceptions=exceptions,
                exceptions_path=str(args.exceptions) if args.exceptions is not None else None,
            )
        except (ComparisonError, ExceptionError) as err:
            print(f"error: {err}", file=sys.stderr)
            raise SystemExit(2) from err
        _render_and_emit(
            render_dir=render_dir,
            evaluations=evaluations,
            selectors=args.cases,
            fog=args.fog,
            probe_set=probe_set,
            as_json=args.json,
            payload=comparison,
            text_body=format_comparison(comparison),
            revision=revision,
        )
        if comparison["exit_code"] != 0:
            raise SystemExit(comparison["exit_code"])
        return

    evaluations = [_evaluate_case(args.benchmark, case, probe_set) for case in cases]
    results = [ev.result for ev in evaluations]
    if all("skipped" in r for r in results):
        print(json.dumps(results) if args.json else format_report(results, focused=focused))
        raise SystemExit(f"No benchmark maps found under {args.benchmark}")
    _render_and_emit(
        render_dir=render_dir,
        evaluations=evaluations,
        selectors=args.cases,
        fog=args.fog,
        probe_set=probe_set,
        as_json=args.json,
        payload=results,
        text_body=format_report(results, focused=focused),
    )


if __name__ == "__main__":
    main()
