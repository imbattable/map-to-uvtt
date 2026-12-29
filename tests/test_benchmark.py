import json
from pathlib import Path

import numpy as np
from api_client import post_grid
from PIL import Image, ImageDraw

from scripts.benchmark.runner import (
    CASES,
    GEOMETRY_VERSION,
    PROBE_VERSION,
    REPORT_VERSION,
    Case,
    format_report,
    load_geometry,
    load_report,
    main,
    run_benchmark,
    score_lights,
    score_portals,
    score_walls,
    select_cases,
)

SQUARE = [[(2.0, 2.0), (8.0, 2.0), (8.0, 8.0), (2.0, 8.0), (2.0, 2.0)]]


def test_identical_walls_score_f1_one():
    result = score_walls(SQUARE, SQUARE, [])
    assert result["f1"] == 1.0


def test_walls_beyond_tolerance_score_zero_and_within_score_one():
    shifted = [[(x + 0.2, y) for x, y in SQUARE[0]]]
    assert score_walls(shifted, SQUARE, [], tol=0.3)["f1"] == 1.0
    far = [[(x + 20.0, y + 20.0) for x, y in SQUARE[0]]]
    assert score_walls(far, SQUARE, [], tol=0.3)["f1"] == 0.0


def test_missing_half_of_the_key_halves_recall_but_keeps_precision():
    half = [[(2.0, 2.0), (8.0, 2.0), (8.0, 8.0)]]
    result = score_walls(half, SQUARE, [])
    assert result["precision"] == 1.0
    assert 0.45 < result["recall"] < 0.55


def test_draft_wall_across_a_key_portal_is_not_a_false_positive():
    key = [[(0.0, 0.0), (4.0, 0.0)], [(6.0, 0.0), (10.0, 0.0)]]
    portal = [{"a": (4.0, 0.0), "b": (6.0, 0.0)}]
    draft = [[(0.0, 0.0), (10.0, 0.0)]]
    assert score_walls(draft, key, portal)["precision"] == 1.0
    assert score_walls(draft, key, [])["precision"] < 1.0


def test_portals_match_on_centre_position():
    key = [{"a": (0.0, 0.0), "b": (1.0, 0.0)}, {"a": (5.0, 5.0), "b": (5.0, 6.0)}]
    draft = [{"bounds": [(0.1, 0.1), (1.1, 0.1)]}, {"bounds": [(20.0, 20.0), (21.0, 20.0)]}]
    result = score_portals(draft, key)
    assert (result["tp"], result["fp"], result["fn"]) == (1, 1, 1)


def test_lights_are_scored_only_when_the_key_has_lights():
    draft = [{"position": [3.0, 3.0]}]
    assert score_lights(draft, []) == {"scored": False, "fp": 1}
    result = score_lights(draft, [(3.2, 3.0), (9.0, 9.0)])
    assert (result["tp"], result["fp"], result["fn"]) == (1, 0, 1)


def _room(ppg: int = 40) -> np.ndarray:
    """A 10x10-grid battlemat: dark void around a light floor from (2, 2) to (8, 8)."""
    pixels = np.full((10 * ppg, 10 * ppg, 3), 20, np.uint8)
    pixels[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (190, 180, 160)
    return pixels


def _write_case(
    root: Path,
    folder: str = "a",
    name: str = "room",
    lights: bool = False,
    *,
    pixels: np.ndarray | None = None,
    walls: list | None = None,
    portals: list[dict] | None = None,
) -> Case:
    case_dir = root / folder
    case_dir.mkdir(parents=True)
    Image.fromarray(_room() if pixels is None else pixels).save(case_dir / "map.png")
    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [
            [{"x": x, "y": y} for x, y in line] for line in (SQUARE if walls is None else walls)
        ],
        "portals": portals or [],
        "lights": [{"position": {"x": 5, "y": 5}}] if lights else [],
    }
    (case_dir / "key.dd2vtt").write_text(json.dumps(key), encoding="utf8")
    return Case(name, "core", f"{folder}/map.png", f"{folder}/key.dd2vtt")


def test_run_benchmark_reports_each_case_and_skips_missing_ones(tmp_path: Path):
    cases = [
        _write_case(tmp_path, "a", "room", lights=False),
        Case("absent", "core", "nope/map.png", "nope/key.dd2vtt"),
    ]
    cases[0].group = "generator"
    results = run_benchmark(tmp_path, cases)
    assert [r["id"] for r in results] == ["room", "absent"]
    room = results[0]
    assert room["walls"]["f1"] > 0.9
    assert room["lights"]["scored"] is False
    assert results[1]["skipped"]
    assert "skipped: files not found" in format_report(results)


def test_json_report_includes_strategy_data_and_skipped_maps(tmp_path: Path, capsys):
    case = CASES[0]
    (tmp_path / case.image).parent.mkdir(parents=True)
    Image.fromarray(_room()).save(tmp_path / case.image)
    key = {"resolution": {"map_size": {"x": 10, "y": 10}}}
    (tmp_path / case.key).write_text(json.dumps(key), encoding="utf8")

    main(["--benchmark", str(tmp_path), "--json"])
    results = json.loads(capsys.readouterr().out)
    assert results[0]["id"] == case.id
    assert set(results[0]["strategies"]) == {"floor-boundary", "paired-edges"}
    assert [r["id"] for r in results if "skipped" in r] == [c.id for c in CASES[1:]]


def test_both_strategies_are_scored_and_the_summary_keeps_the_auto_pick(tmp_path: Path):
    room = _write_case(tmp_path)
    results = run_benchmark(tmp_path, [room])
    result = results[0]
    assert result["auto_strategy"] == "floor-boundary"
    strategies = result["strategies"]
    assert set(strategies) == {"floor-boundary", "paired-edges"}
    assert result["walls"] == strategies["floor-boundary"]["walls"]
    assert result["walls"]["f1"] == 1.0
    assert strategies["paired-edges"]["walls"]["f1"] == 0.0

    report = format_report(results)
    assert "wall F1 1.00 (P 1.00 R 1.00) | portals 0/0, 0 extra | lights not scored" in report
    assert "floor-boundary (auto)" in report
    assert "paired-edges" in report and report.count("(auto)") == 1


def test_room_and_pillar_are_scored_together_and_separately_against_key_walls(tmp_path: Path):
    pixels = _room()
    pixels[160:224, 160:224] = 20
    pillar = [(4, 4), (5.6, 4), (5.6, 5.6), (4, 5.6), (4, 4)]
    case = _write_case(tmp_path, pixels=pixels, walls=[*SQUARE, pillar])
    results = run_benchmark(tmp_path, [case])

    floor = results[0]["strategies"]["floor-boundary"]
    structural, outlines = floor["structural_walls"], floor["object_outlines"]
    assert results[0]["walls"]["f1"] == 1.0
    assert structural["draft_count"] == outlines["draft_count"] == 1
    assert 23 < structural["draft_length"] < 25 and 5 < outlines["draft_length"] < 7
    assert structural["precision"] == outlines["precision"] == 1.0
    assert 0.75 < structural["recall"] < 0.85 and 0.15 < outlines["recall"] < 0.25
    empty = results[0]["strategies"]["paired-edges"]
    for layer in (empty["structural_walls"], empty["object_outlines"]):
        assert layer["draft_count"] == layer["draft_length"] == layer["f1"] == 0

    report = format_report(results)
    assert f"structural 1 ({structural['draft_length']} grid)" in report
    assert f"object outlines 1 ({outlines['draft_length']} grid)" in report
    assert "object outlines 0 (0.0 grid) F1 0.000 (P 0.000 R 0.000)" in report


def test_room_with_one_door_counts_as_one_continuous_perimeter(tmp_path: Path):
    pixels = _room()
    pixels[76:85, 160:201] = (150, 90, 40)
    case = _write_case(
        tmp_path, pixels=pixels, portals=[{"bounds": [{"x": 4, "y": 2}, {"x": 5, "y": 2}]}]
    )
    (room,) = run_benchmark(tmp_path, [case])
    floor = room["strategies"]["floor-boundary"]
    assert floor["portals"]["tp"] == 1
    assert floor["structural_walls"]["draft_count"] == 1
    assert 22 < floor["structural_walls"]["draft_length"] < 24


def test_portal_matches_misses_and_extras_are_per_strategy(tmp_path: Path):
    pixels = _room()
    for y in (80, 320):
        pixels[y - 2 : y + 2, 160:201] = (150, 90, 40)
    portals = [
        {"bounds": [{"x": 4, "y": 2}, {"x": 5, "y": 2}]},
        {"bounds": [{"x": 8, "y": 4}, {"x": 8, "y": 5}]},
    ]
    case = _write_case(tmp_path, pixels=pixels, portals=portals)
    results = run_benchmark(tmp_path, [case])
    strategies = results[0]["strategies"]
    floor = strategies["floor-boundary"]["portals"]
    paired = strategies["paired-edges"]["portals"]
    assert (floor["tp"], floor["fn"], floor["fp"]) == (1, 1, 1)
    assert (paired["tp"], paired["fn"], paired["fp"]) == (0, 2, 0)
    report = format_report(results)
    assert "portals 1 matched, 1 missed, 1 extra" in report
    assert "portals 0 matched, 2 missed, 0 extra" in report


def test_grid_reports_the_editors_choices_but_walls_use_the_answer_key(tmp_path: Path):
    # The key's embedded art is 50 px/grid, but the first battlemat is only 40 px/grid.
    cases = [_write_case(tmp_path), _write_case(tmp_path, "b", "larger", pixels=_room(50))]
    results = run_benchmark(tmp_path, cases)
    report = format_report(results)
    for case, result in zip(cases, results, strict=True):
        editor = post_grid((tmp_path / case.image).read_bytes()).json()
        grid = result["grid"]
        assert grid["top"] == editor["size"]
        assert grid["runners_up"] == editor["runnersUp"]
        assert result["walls"]["f1"] == 1.0
        runners = ", ".join(map(str, editor["runnersUp"]))
        assert f"grid (px) top {editor['size']}, runners-up {runners}" in report
    assert results[0]["grid"]["key_offered"] is False
    assert results[1]["grid"]["key_offered"] is True
    assert "answer key 40: not offered" in report and "answer key 50: offered" in report


def test_near_misses_count_ends_within_half_a_grid_of_another_walls_side(tmp_path: Path):
    pixels = np.full((400, 400, 3), 190, np.uint8)
    pixels[:8], pixels[-8:] = 150, 230  # A non-uniform border picks Paired edges.
    pixels[195:205, 40:360] = 20  # Wall along y=5.
    pixels[40:181, 95:105] = 20  # Stops at 4.5.
    pixels[40:172, 295:305] = 20  # More than half a grid away.
    results = run_benchmark(tmp_path, [_write_case(tmp_path, pixels=pixels)])
    strategies = results[0]["strategies"]
    assert strategies["paired-edges"]["near_misses"] == 1
    assert strategies["floor-boundary"]["near_misses"] == 0
    report = format_report(results)
    assert "paired-edges (auto)" in report
    assert "near-miss ends 1" in report


def test_dent_measures_the_draft_wall_beside_a_portal_even_when_the_key_has_none(tmp_path: Path):
    straight, dented = _room(), _room()
    straight[318:322, 160:201] = (150, 90, 40)
    dented[316:328, 160:201] = (150, 90, 40)  # Projects 0.2 grid past the floor.
    # The rectangular room now fits a straight face. Keep a diagonal control
    # where the detector must leave the original contour for the scorer.
    diagonal = Image.fromarray(dented)
    ImageDraw.Draw(diagonal).polygon(
        [(80, 80), (320, 80), (80, 270)], fill=diagonal.getpixel((0, 0))
    )
    cases = [
        _write_case(tmp_path, "a", "straight", pixels=straight),
        _write_case(tmp_path, "b", "dented", pixels=np.asarray(diagonal)),
        _write_case(tmp_path, "c", "no-portal"),
        _write_case(tmp_path, "d", "fitted", pixels=dented),
    ]
    results = run_benchmark(tmp_path, cases)
    flat, bent, plain, fitted = [r["strategies"]["floor-boundary"] for r in results]
    assert flat["portals"]["fp"] == bent["portals"]["fp"] == fitted["portals"]["fp"] == 1
    assert flat["max_dent"] == plain["max_dent"] == fitted["max_dent"] == 0
    assert 0.1 < bent["max_dent"] < 0.25
    assert f"max dent {bent['max_dent']:.3f} grid" in format_report(results)


def test_report_lists_generator_group_separately_from_core(tmp_path: Path):
    core = _write_case(tmp_path, "a", "core-room", lights=True)
    gen = _write_case(tmp_path, "b", "gen-room", lights=False)
    gen.group = "generator"
    text = format_report(run_benchmark(tmp_path, [core, gen]))
    assert text.index("core-room") < text.index("Generator") < text.index("gen-room")


def test_select_cases_resolves_full_ids_and_unique_numeric_prefixes():
    selected = select_cases(["05", "x-guard-room", "05-bone-crypt"])
    assert [c.id for c in selected] == ["05-bone-crypt", "x-guard-room"]


def test_select_cases_rejects_unknown_and_ambiguous_selectors():
    import pytest

    with pytest.raises(ValueError, match="Unknown"):
        select_cases(["99"])
    with pytest.raises(ValueError, match="Unknown"):
        select_cases(["bone"])
    with pytest.raises(ValueError, match="Ambiguous"):
        select_cases(["0"])
    two = [
        Case("01-first", "core", "a.png", "a.uvtt"),
        Case("01-second", "core", "b.png", "b.uvtt"),
    ]
    with pytest.raises(ValueError, match="Ambiguous"):
        select_cases(["01"], two)


def test_cli_case_flag_runs_selected_cases_and_marks_focused_runs(tmp_path: Path, capsys):
    case = CASES[4]  # 05-bone-crypt
    (tmp_path / case.image).parent.mkdir(parents=True)
    Image.fromarray(_room()).save(tmp_path / case.image)
    key = {"resolution": {"map_size": {"x": 10, "y": 10}}}
    (tmp_path / case.key).write_text(json.dumps(key), encoding="utf8")

    main(["--benchmark", str(tmp_path), "--case", "05"])
    out = capsys.readouterr().out
    assert "Focused run" in out
    assert "05-bone-crypt" in out
    assert "01-weeping-crypt" not in out

    main(["--benchmark", str(tmp_path), "--case", "05", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert [r["id"] for r in payload] == ["05-bone-crypt"]


def test_cli_rejects_unknown_case_with_exit_code_2_and_empty_stdout(tmp_path: Path, capsys):
    import pytest

    with pytest.raises(SystemExit) as exc:
        main(["--benchmark", str(tmp_path), "--case", "99", "--json"])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Unknown" in captured.err


def test_wall_scores_keep_full_precision_and_round_only_for_display():
    # A 100-grid wall missing a 0.35-grid piece at one end drops recall slightly below 1.0,
    # enough to round to 1.000 at 3 decimals, yet strictly < 1.0 unrounded.
    key = [[(0.0, 0.0), (100.0, 0.0)]]
    draft = [[(0.0, 0.0), (99.65, 0.0)]]
    result = score_walls(draft, key, [], tol=0.3)
    assert result["recall"] < 1.0
    assert result["f1"] < 1.0
    assert result["f1"] != round(result["f1"], 3)


def test_report_separates_core_extra_and_generator_groups(tmp_path: Path):
    core = _write_case(tmp_path, "a", "01-core")
    extra = _write_case(tmp_path, "b", "x-extra")
    extra.group = "extra"
    gen = _write_case(tmp_path, "c", "g-gen")
    gen.group = "generator"
    text = format_report(run_benchmark(tmp_path, [core, extra, gen]))
    assert text.index("Core maps") < text.index("01-core")
    assert text.index("01-core") < text.index("Extra maps") < text.index("x-extra")
    assert text.index("x-extra") < text.index("Generator maps") < text.index("g-gen")


def test_render_saves_versioned_report_and_geometry_round_trip(tmp_path: Path, capsys, monkeypatch):
    case = CASES[4]  # 05-bone-crypt
    (tmp_path / case.image).parent.mkdir(parents=True)
    pixels = _room(40)
    pixels[76:85, 160:201] = (150, 90, 40)  # door along top wall
    Image.fromarray(pixels).save(tmp_path / case.image)
    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [[{"x": x, "y": y} for x, y in SQUARE[0]]],
        "objects_line_of_sight": [
            [
                {"x": 4, "y": 4},
                {"x": 5, "y": 4},
                {"x": 5, "y": 5},
                {"x": 4, "y": 5},
                {"x": 4, "y": 4},
            ]
        ],
        "portals": [{"bounds": [{"x": 4, "y": 2}, {"x": 5, "y": 2}], "closed": True}],
        "lights": [{"position": {"x": 5, "y": 5}}],
    }
    (tmp_path / case.key).write_text(json.dumps(key), encoding="utf8")

    import scripts.benchmark.runner as bench

    calls: list[str] = []
    real_detect = bench.detect_draft

    def spy_detect(rgb, ppg, strategy=None):
        calls.append(str(strategy))
        return real_detect(rgb, ppg, strategy)

    monkeypatch.setattr(bench, "detect_draft", spy_detect)

    out_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(out_dir), "--json"])
    stdout = capsys.readouterr().out
    cli_results = json.loads(stdout)
    assert [r["id"] for r in cli_results] == ["05-bone-crypt"]
    assert len(calls) == 2  # captured once per strategy, not rerun for storage/rendering

    report = load_report(out_dir)
    assert report["version"] == REPORT_VERSION
    assert report["revision"]
    assert report["scope"] == "focused"
    assert report["case_ids"] == ["05-bone-crypt"]
    assert report["tolerances"] == {"wall": 0.3, "portal": 0.75, "light": 1.0}
    assert report["probe_version"] == PROBE_VERSION
    assert len(report["cases"]) == 1

    saved_case = report["cases"][0]
    assert saved_case["id"] == "05-bone-crypt"
    assert saved_case["group"] == "core"
    assert len(saved_case["fingerprints"]["input_sha256"]) == 64
    assert len(saved_case["fingerprints"]["key_sha256"]) == 64
    assert saved_case["confirmed_grid"]["pixels_per_grid"] == 40.0
    assert saved_case["confirmed_grid"]["map_size"] == {"x": 10, "y": 10}
    assert saved_case["confirmed_grid"]["image_size"] == {"width": 400, "height": 400}
    assert saved_case["auto_strategy"] == cli_results[0]["auto_strategy"]
    assert saved_case["strategies"] == cli_results[0]["strategies"]

    geom = load_geometry(out_dir / saved_case["artifacts"]["geometry"])
    assert geom["version"] == GEOMETRY_VERSION
    assert geom["case_id"] == "05-bone-crypt"
    assert geom["confirmed_grid"]["pixels_per_grid"] == 40.0
    assert geom["auto_strategy"] == saved_case["auto_strategy"]
    assert len(geom["key"]["structural_walls"]) == 1
    assert len(geom["key"]["object_outlines"]) == 1
    assert len(geom["key"]["portals"]) == 1
    assert geom["key"]["lights"] == [{"position": [5, 5]}]
    assert set(geom["strategies"]) == {"floor-boundary", "paired-edges"}
    floor_geom = geom["strategies"]["floor-boundary"]
    assert floor_geom["structural_walls"]
    assert floor_geom["portals"]


def test_render_overlays_align_at_differing_resolutions_and_distinguish_features(tmp_path: Path):
    from scripts.benchmark.render import OVERLAY_COLORS

    case = CASES[4]  # 05-bone-crypt
    (tmp_path / case.image).parent.mkdir(parents=True)
    pixels = _room(40)  # 400x400 -> confirmed grid = 40 px/grid
    pixels[160:224, 160:224] = 20  # dark pillar at (4..5.6, 4..5.6)
    pixels[76:85, 160:201] = (150, 90, 40)  # door at (4..5, 2)
    Image.fromarray(pixels).save(tmp_path / case.image)

    # Answer key claims pixels_per_grid=50 (different resolution), map_size=10x10.
    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [[{"x": x, "y": y} for x, y in SQUARE[0]]],
        "objects_line_of_sight": [
            [
                {"x": 4, "y": 4},
                {"x": 5, "y": 4},
                {"x": 5, "y": 5},
                {"x": 4, "y": 5},
                {"x": 4, "y": 4},
            ]
        ],
        "portals": [{"bounds": [{"x": 4, "y": 2}, {"x": 5, "y": 2}], "closed": True}],
        "lights": [{"position": {"x": 6, "y": 6}}],
    }
    (tmp_path / case.key).write_text(json.dumps(key), encoding="utf8")

    out_dir = tmp_path / "ref"
    main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(out_dir)])

    case_dir = out_dir / case.id
    names = ("input.png", "key.png", "floor-boundary.png", "paired-edges.png")
    images = {name: np.asarray(Image.open(case_dir / name).convert("RGB")) for name in names}

    # Identical extent and legend height across all four outputs.
    shapes = {img.shape for img in images.values()}
    assert len(shapes) == 1
    height, width, _ = next(iter(shapes))
    assert width == 400 and height > 400

    # input.png preserves battlemat pixels untouched in the map area.
    assert np.array_equal(images["input.png"][:400, :400], pixels)

    # key.png aligns using confirmed grid (40 px/grid), NOT key's 50 px/grid.
    key_img = images["key.png"]
    assert tuple(key_img[200, 80]) == OVERLAY_COLORS["structural_wall"]  # (2, 5) * 40
    assert tuple(key_img[200, 100]) == (190, 180, 160)  # (2, 5) * 50 is untouched floor
    assert tuple(key_img[160, 180]) == OVERLAY_COLORS["object_outline"]  # (4.5, 4) * 40
    assert tuple(key_img[80, 180]) == OVERLAY_COLORS["portal"]  # (4.5, 2) * 40
    assert tuple(key_img[240, 240]) == OVERLAY_COLORS["light"]  # (6, 6) * 40

    # floor-boundary.png distinguishes structural walls, object outlines and portals.
    fb_map = images["floor-boundary.png"][:400, :400]
    for feature in ("structural_wall", "object_outline", "portal"):
        color = np.asarray(OVERLAY_COLORS[feature], dtype=np.uint8)
        assert np.any(np.all(fb_map == color, axis=-1)), f"missing {feature} on floor-boundary.png"

    # Legend bar below the map displays colour swatches for all feature kinds.
    legend = key_img[400:, :]
    for feature in ("structural_wall", "object_outline", "portal", "light"):
        color = np.asarray(OVERLAY_COLORS[feature], dtype=np.uint8)
        assert np.any(np.all(legend == color, axis=-1)), f"missing {feature} swatch in legend"


def test_render_refuses_to_overwrite_existing_reference(tmp_path: Path, capsys):
    import pytest

    case = CASES[4]
    (tmp_path / case.image).parent.mkdir(parents=True)
    Image.fromarray(_room()).save(tmp_path / case.image)
    (tmp_path / case.key).write_text(
        json.dumps({"resolution": {"map_size": {"x": 10, "y": 10}}}), encoding="utf8"
    )

    out_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(out_dir)])
    capsys.readouterr()
    sentinel = out_dir / "report.json"
    original_bytes = sentinel.read_bytes()

    with pytest.raises(SystemExit) as exc:
        main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(out_dir), "--json"])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "already exists" in captured.err.lower() or "overwrite" in captured.err.lower()
    assert sentinel.read_bytes() == original_bytes


def test_render_rejects_paths_outside_benchmark_area_and_benchmark_root(tmp_path: Path, capsys):
    import pytest

    bench_root = tmp_path / "bench"
    outside = tmp_path / "tracked_outside"
    case = CASES[4]
    (bench_root / case.image).parent.mkdir(parents=True)
    Image.fromarray(_room()).save(bench_root / case.image)
    (bench_root / case.key).write_text(
        json.dumps({"resolution": {"map_size": {"x": 10, "y": 10}}}), encoding="utf8"
    )

    with pytest.raises(SystemExit) as exc:
        main(["--benchmark", str(bench_root), "--case", "05", "--render", str(outside), "--json"])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert not outside.exists()

    with pytest.raises(SystemExit) as exc:
        main(
            ["--benchmark", str(bench_root), "--case", "05", "--render", str(bench_root), "--json"]
        )
    assert exc.value.code == 2
    assert capsys.readouterr().out == ""


def test_render_enforces_git_ignored_location_inside_git_repo(tmp_path: Path, capsys):
    import os
    import subprocess

    import pytest

    git_env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, env=git_env, check=True)
    (repo / ".gitignore").write_text(
        "benchmark/*\n!benchmark/manifest.md\n!benchmark/unignored/\n"
        "benchmark/unignored/*\n!benchmark/unignored/report.json\n",
        encoding="utf8",
    )
    (repo / "docs").mkdir()
    (repo / "benchmark").mkdir()
    (repo / "benchmark" / "manifest.md").write_text("manifest\n", encoding="utf8")

    # 1. --benchmark <repo> --render <repo>/docs/renders must be rejected (not ignored).
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--benchmark",
                str(repo),
                "--case",
                "05",
                "--render",
                str(repo / "docs" / "renders"),
                "--json",
            ]
        )
    assert exc.value.code == 2
    assert not (repo / "docs" / "renders").exists()
    capsys.readouterr()

    # 2. Un-ignored nested report.json under ignored parent must be rejected.
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--benchmark",
                str(repo),
                "--case",
                "05",
                "--render",
                str(repo / "benchmark" / "unignored"),
                "--json",
            ]
        )
    assert exc.value.code == 2
    capsys.readouterr()

    # 3. Directory with a nested tracked file (even if deleted from working tree) must be rejected.
    tracked_dir = repo / "benchmark" / "tracked_dir"
    tracked_dir.mkdir()
    tracked_file = tracked_dir / "keep.txt"
    tracked_file.write_text("tracked\n", encoding="utf8")
    subprocess.run(
        ["git", "add", "-f", "benchmark/tracked_dir/keep.txt"], cwd=repo, env=git_env, check=True
    )
    tracked_file.unlink()
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--benchmark",
                str(repo),
                "--case",
                "05",
                "--render",
                str(tracked_dir),
                "--json",
            ]
        )
    assert exc.value.code == 2
    capsys.readouterr()

    # 4. Symlink / junction inside ignored dir escaping to non-ignored tracked dir must be rejected.
    docs_target = repo / "docs" / "target"
    docs_target.mkdir()
    link_dir = repo / "benchmark" / "link_out"
    try:
        link_dir.symlink_to(docs_target, target_is_directory=True)
    except OSError:
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_dir), str(docs_target)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--benchmark",
                str(repo),
                "--case",
                "05",
                "--render",
                str(link_dir / "sub"),
                "--json",
            ]
        )
    assert exc.value.code == 2
    assert not (docs_target / "sub").exists()
    capsys.readouterr()

    # 5. Legitimate ignored subdirectory inside the git repo succeeds.
    case = CASES[4]
    (repo / "benchmark" / case.image).parent.mkdir(parents=True)
    Image.fromarray(_room()).save(repo / "benchmark" / case.image)
    (repo / "benchmark" / case.key).write_text(
        json.dumps({"resolution": {"map_size": {"x": 10, "y": 10}}}), encoding="utf8"
    )
    valid_out = repo / "benchmark" / "ref1"
    main(
        [
            "--benchmark",
            str(repo / "benchmark"),
            "--case",
            "05",
            "--render",
            str(valid_out),
            "--json",
        ]
    )
    assert (valid_out / "report.json").is_file()

    # 6. Non-ASCII ignored paths (both cp1252 and wider UTF-8) must succeed cleanly.
    from scripts.benchmark.runner import _check_git_ignored_dir

    for non_ascii in ("café", "日本語"):
        target = repo / "benchmark" / non_ascii
        _check_git_ignored_dir(target, target)


def test_render_allows_local_ignored_benchmark_dir_when_benchmark_points_elsewhere(
    tmp_path: Path, monkeypatch
):
    import scripts.benchmark.runner as bench

    main_bench = tmp_path / "main_checkout" / "benchmark"
    worktree_bench = tmp_path / "worktree" / "benchmark"
    case = CASES[4]
    (main_bench / case.image).parent.mkdir(parents=True)
    Image.fromarray(_room()).save(main_bench / case.image)
    (main_bench / case.key).write_text(
        json.dumps({"resolution": {"map_size": {"x": 10, "y": 10}}}), encoding="utf8"
    )

    monkeypatch.setattr(bench, "_DEFAULT_BENCHMARK_DIR", worktree_bench)
    out_dir = worktree_bench / "candidate"
    main(["--benchmark", str(main_bench), "--case", "05", "--render", str(out_dir)])
    assert (out_dir / "report.json").is_file()


def _setup_case_files(root: Path, case: Case, *, pixels: np.ndarray | None = None) -> None:
    (root / case.image).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(_room() if pixels is None else pixels).save(root / case.image)
    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [[{"x": x, "y": y} for x, y in SQUARE[0]]],
        "portals": [],
        "lights": [{"position": {"x": 5, "y": 5}}],
    }
    (root / case.key).write_text(json.dumps(key), encoding="utf8")


def test_compare_identical_run_passes_with_zero_deltas_in_text_and_json(tmp_path: Path, capsys):
    case = CASES[4]  # 05-bone-crypt
    _setup_case_files(tmp_path, case)
    ref_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(ref_dir)])
    capsys.readouterr()

    main(["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "pass"
    assert payload["exit_code"] == 0
    assert payload["scope"] == "focused"
    assert payload["full_suite"] is False
    assert payload["reference"]["revision"]
    assert payload["candidate"]["revision"]
    assert len(payload["cases"]) == 1
    compared = payload["cases"][0]
    assert compared["id"] == "05-bone-crypt"
    assert compared["status"] == "pass"
    assert compared["auto_strategy"]["switched"] is False
    assert "grid" in compared and "lights" in compared
    assert set(compared["strategies"]) == {"floor-boundary", "paired-edges", "auto"}
    for track in compared["strategies"].values():
        assert track["status"] == "pass"
        assert "object_outlines" in track
        for metric in track["metrics"].values():
            assert metric["delta"] == 0
            assert metric["verdict"] == "unchanged"

    main(["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir)])
    text = capsys.readouterr().out
    assert "05-bone-crypt" in text
    assert "Focused comparison" in text
    assert "not a full-suite pass" in text
    assert "floor-boundary" in text and "paired-edges" in text and "auto" in text
    assert "PASS" in text


def test_compare_matches_reordered_cases_and_accepts_differing_revisions(
    tmp_path: Path, capsys, monkeypatch
):
    c1, c5 = CASES[0], CASES[4]
    _setup_case_files(tmp_path, c1)
    _setup_case_files(tmp_path, c5)
    ref_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--case", "05", "--case", "01", "--render", str(ref_dir)])
    capsys.readouterr()

    # Mutate reference revision to simulate an earlier commit; cases are stored [05, 01].
    report_path = ref_dir / "report.json"
    saved = json.loads(report_path.read_text(encoding="utf8"))
    saved["revision"] = "oldrev123456"
    report_path.write_text(json.dumps(saved, indent=2), encoding="utf8")

    import scripts.benchmark.runner as bench

    detect_calls = 0
    real_detect = bench.detect_draft

    def spy_detect(rgb, ppg, strategy=None):
        nonlocal detect_calls
        detect_calls += 1
        return real_detect(rgb, ppg, strategy)

    monkeypatch.setattr(bench, "detect_draft", spy_detect)

    # Candidate selects in opposite order [01, 05].
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--case",
            "01",
            "--case",
            "05",
            "--compare",
            str(ref_dir),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert detect_calls == 4  # 2 strategies x 2 cases; old detector is never rerun
    assert payload["status"] == "pass"
    assert payload["exit_code"] == 0
    assert payload["reference"]["revision"] == "oldrev123456"
    assert payload["candidate"]["revision"] != "oldrev123456"
    assert [c["id"] for c in payload["cases"]] == [c1.id, c5.id]

    main(["--benchmark", str(tmp_path), "--case", "01", "--case", "05", "--compare", str(ref_dir)])
    text = capsys.readouterr().out
    assert "oldrev123456" in text
    assert payload["candidate"]["revision"] in text
    assert text.index(c1.id) < text.index(c5.id)


def test_compare_flags_regression_hidden_by_rounding_and_gains_cannot_cancel(
    tmp_path: Path, capsys
):
    import pytest

    case = CASES[4]
    _setup_case_files(tmp_path, case)
    ref_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(ref_dir)])
    capsys.readouterr()

    # Reference has slightly higher structural F1 on paired-edges (0.0002 vs 0.0000; both round
    # to 0.000 at 3 decimals), while floor-boundary combined F1 improves (0.80 -> 1.00).
    report_path = ref_dir / "report.json"
    saved = json.loads(report_path.read_text(encoding="utf8"))
    fb = saved["cases"][0]["strategies"]["floor-boundary"]
    pe = saved["cases"][0]["strategies"]["paired-edges"]
    pe["structural_walls"]["f1"] = 0.0002  # > 0.0000 by 0.0002 (rounds to 0.000 at 3 decimals)
    fb["walls"]["f1"] = 0.80  # candidate is 1.0 -> big improvement that must NOT cancel regression
    report_path.write_text(json.dumps(saved, indent=2), encoding="utf8")

    with pytest.raises(SystemExit) as exc:
        main(["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir), "--json"])
    assert exc.value.code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "regression"
    assert payload["exit_code"] == 1
    pe_metrics = payload["cases"][0]["strategies"]["paired-edges"]["metrics"]
    fb_metrics = payload["cases"][0]["strategies"]["floor-boundary"]["metrics"]
    assert pe_metrics["structural_walls.f1"]["verdict"] == "regressed"
    assert pe_metrics["structural_walls.f1"]["delta"] < 0
    assert fb_metrics["walls.f1"]["verdict"] == "improved"
    assert fb_metrics["walls.f1"]["delta"] > 0

    with pytest.raises(SystemExit) as exc_text:
        main(["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir)])
    assert exc_text.value.code == 1
    text = capsys.readouterr().out
    assert "REGRESSION" in text
    assert "0.0002 -> 0.0000 (-0.0002)" in text


def test_compare_reports_fails_on_every_metric_regression_direction():
    import copy

    from scripts.benchmark.compare import compare_reports

    base_strategy = {
        "walls": {
            "precision": 0.9,
            "recall": 0.9,
            "f1": 0.9,
            "draft_count": 1,
            "draft_length": 10.0,
        },
        "structural_walls": {
            "precision": 0.9,
            "recall": 0.9,
            "f1": 0.9,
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
        "portals": {"scored": True, "tp": 2, "fp": 1, "fn": 1},
        "max_dent": 0.1,
        "near_misses": 1,
    }
    base_report = {
        "version": REPORT_VERSION,
        "revision": "rev-a",
        "scope": "focused",
        "selectors": ["05"],
        "case_ids": ["05-bone-crypt"],
        "tolerances": {"wall": 0.3, "portal": 0.75, "light": 1.0},
        "probe_version": PROBE_VERSION,
        "cases": [
            {
                "id": "05-bone-crypt",
                "group": "core",
                "grid": {"top": 40, "runners_up": [], "answer_key": 40.0, "key_offered": True},
                "auto_strategy": "floor-boundary",
                "strategies": {
                    "floor-boundary": copy.deepcopy(base_strategy),
                    "paired-edges": copy.deepcopy(base_strategy),
                },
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

    mutations = [
        ("structural_walls.precision", ("structural_walls", "precision"), 0.89),
        ("structural_walls.recall", ("structural_walls", "recall"), 0.89),
        ("structural_walls.f1", ("structural_walls", "f1"), 0.89),
        ("walls.precision", ("walls", "precision"), 0.89),
        ("walls.recall", ("walls", "recall"), 0.89),
        ("walls.f1", ("walls", "f1"), 0.89),
        ("portals.tp", ("portals", "tp"), 1),
        ("portals.fn", ("portals", "fn"), 2),
        ("portals.fp", ("portals", "fp"), 2),
        ("near_misses", ("near_misses",), 2),
        ("max_dent", ("max_dent",), 0.11),
    ]
    for metric_name, path, bad_value in mutations:
        cand = copy.deepcopy(base_report)
        cand["revision"] = "rev-b"
        target = cand["cases"][0]["strategies"]["paired-edges"]
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = bad_value
        res = compare_reports(base_report, cand)
        assert res["status"] == "regression", f"expected regression for {metric_name}"
        assert res["exit_code"] == 1
        assert res["cases"][0]["strategies"]["paired-edges"]["metrics"][metric_name]["verdict"] == (
            "regressed"
        )


def test_compare_reports_auto_strategy_switch_independently_of_named_strategies(
    tmp_path: Path, capsys
):
    import pytest

    case = CASES[4]
    _setup_case_files(tmp_path, case)
    ref_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(ref_dir)])
    capsys.readouterr()

    # In the synthetic room, floor-boundary scores 1.0 and paired-edges scores 0.0,
    # and auto_strategy is "floor-boundary".
    # Flip reference auto_strategy to "paired-edges" and swap reference scores so that:
    # - named strategies match candidate identically (0 delta)
    # - reference auto ("paired-edges" in ref? No: let's keep named strategies identical,
    #   make reference auto = "paired-edges" -> candidate auto = "floor-boundary" improves,
    #   and in a second case make reference auto = "floor-boundary" while candidate switches
    #   to "paired-edges" -> auto regresses even though named strategies are unchanged!)
    report_path = ref_dir / "report.json"
    saved = json.loads(report_path.read_text(encoding="utf8"))
    saved["cases"][0]["auto_strategy"] = "paired-edges"
    report_path.write_text(json.dumps(saved, indent=2), encoding="utf8")

    # Candidate auto is "floor-boundary" (F1=1.0) vs ref auto "paired-edges" (F1=0.0):
    # named strategies unchanged, auto improved -> passes (exit 0) and reports switch.
    main(["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "pass"
    compared = payload["cases"][0]
    assert compared["auto_strategy"] == {
        "old": "paired-edges",
        "new": "floor-boundary",
        "switched": True,
    }
    assert compared["strategies"]["floor-boundary"]["metrics"]["walls.f1"]["verdict"] == "unchanged"
    assert compared["strategies"]["paired-edges"]["metrics"]["walls.f1"]["verdict"] == "unchanged"
    assert compared["strategies"]["auto"]["metrics"]["walls.f1"]["verdict"] == "improved"

    main(["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir)])
    text = capsys.readouterr().out
    assert "paired-edges -> floor-boundary (SWITCHED)" in text
    assert saved["cases"][0]["fingerprints"]["input_sha256"] in text
    assert saved["cases"][0]["fingerprints"]["key_sha256"] in text

    # Now test a switch that REGRESSES auto while named strategies are unchanged:
    # Make paired-edges in reference have F1=1.0? Better: use compare_reports directly
    # where candidate auto switches from floor-boundary (0.95) to paired-edges (0.70),
    # while both named strategies are identical between ref and cand.
    from scripts.benchmark.compare import compare_reports, format_comparison

    ref_rep = json.loads(report_path.read_text(encoding="utf8"))
    ref_rep["cases"][0]["auto_strategy"] = "floor-boundary"
    cand_rep = json.loads(report_path.read_text(encoding="utf8"))
    cand_rep["cases"][0]["auto_strategy"] = "paired-edges"
    reg = compare_reports(ref_rep, cand_rep)
    assert reg["status"] == "regression"
    assert reg["exit_code"] == 1
    assert reg["cases"][0]["strategies"]["floor-boundary"]["status"] == "pass"
    assert reg["cases"][0]["strategies"]["paired-edges"]["status"] == "pass"
    assert reg["cases"][0]["strategies"]["auto"]["status"] == "regression"
    assert "floor-boundary -> paired-edges (SWITCHED)" in format_comparison(reg)

    # Also verify CLI exit 1 when reference auto was stronger than candidate's current auto.
    ref_rep["cases"][0]["auto_strategy"] = "paired-edges"
    ref_rep["cases"][0]["strategies"]["paired-edges"]["walls"]["f1"] = 0.5  # > 0.0 in cand
    # Keep named paired-edges higher -> fails too, already checked; verify SystemExit(1).
    report_path.write_text(json.dumps(ref_rep, indent=2), encoding="utf8")
    with pytest.raises(SystemExit) as exc:
        main(["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir), "--json"])
    assert exc.value.code == 1
    capsys.readouterr()


def test_compare_rejects_missing_inputs_and_incompatible_references_with_exit_2(
    tmp_path: Path, capsys
):
    import pytest

    case = CASES[4]
    _setup_case_files(tmp_path, case)
    ref_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--case", "05", "--render", str(ref_dir)])
    capsys.readouterr()
    report_path = ref_dir / "report.json"
    original_report = json.loads(report_path.read_text(encoding="utf8"))

    def assert_exit_2(argv: list[str], err_fragment: str) -> None:
        for extra in ([], ["--json"]):
            with pytest.raises(SystemExit) as exc:
                main([*argv, *extra])
            assert exc.value.code == 2
            captured = capsys.readouterr()
            assert captured.out == ""
            assert err_fragment.lower() in captured.err.lower()

    # 1. Missing reference directory
    assert_exit_2(
        ["--benchmark", str(tmp_path), "--case", "05", "--compare", str(tmp_path / "missing")],
        "invalid reference",
    )

    # 2. Missing selected case in reference (case 01 not in reference)
    _setup_case_files(tmp_path, CASES[0])
    assert_exit_2(
        ["--benchmark", str(tmp_path), "--case", "01", "--compare", str(ref_dir)],
        "missing selected case",
    )

    # 3. Missing input battlemat on disk for selected case (must NOT silently skip!)
    (tmp_path / case.image).unlink()
    assert_exit_2(
        ["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir)],
        "incomplete",
    )
    _setup_case_files(tmp_path, case)

    # 4. Incompatible version, tolerances, probe_version, fingerprints, confirmed_grid, skipped
    bad_mutations = [
        ("version", lambda d: d.__setitem__("version", 999), "version"),
        ("tolerance", lambda d: d["tolerances"].__setitem__("wall", 0.5), "tolerance"),
        ("probe_version", lambda d: d.__setitem__("probe_version", 999), "probe_version"),
        (
            "input_sha256",
            lambda d: d["cases"][0]["fingerprints"].__setitem__("input_sha256", "0" * 64),
            "input_sha256",
        ),
        (
            "key_sha256",
            lambda d: d["cases"][0]["fingerprints"].__setitem__("key_sha256", "f" * 64),
            "key_sha256",
        ),
        (
            "confirmed_grid",
            lambda d: d["cases"][0]["confirmed_grid"].__setitem__("pixels_per_grid", 70.0),
            "confirmed grid",
        ),
        (
            "skipped_in_ref",
            lambda d: d["cases"][0].__setitem__("skipped", "files not found"),
            "skipped",
        ),
        (
            "null_tolerance",
            lambda d: d["tolerances"].__setitem__("wall", None),
            "tolerance",
        ),
        (
            "str_tolerance",
            lambda d: d["tolerances"].__setitem__("portal", "0.75"),
            "tolerance",
        ),
        (
            "bool_tolerance",
            lambda d: d["tolerances"].__setitem__("light", True),
            "tolerance",
        ),
        (
            "negative_tolerance",
            lambda d: d["tolerances"].__setitem__("wall", -0.1),
            "tolerance",
        ),
        (
            "null_confirmed_grid_ppg",
            lambda d: d["cases"][0]["confirmed_grid"].__setitem__("pixels_per_grid", None),
            "pixels_per_grid",
        ),
        (
            "nonpositive_confirmed_grid_ppg",
            lambda d: d["cases"][0]["confirmed_grid"].__setitem__("pixels_per_grid", 0.0),
            "pixels_per_grid",
        ),
        (
            "fractional_portal_count",
            lambda d: d["cases"][0]["strategies"]["floor-boundary"]["portals"].__setitem__(
                "tp", 1.5
            ),
            "integer",
        ),
        (
            "negative_near_misses",
            lambda d: d["cases"][0]["strategies"]["floor-boundary"].__setitem__("near_misses", -1),
            "range",
        ),
        (
            "out_of_range_wall_f1",
            lambda d: d["cases"][0]["strategies"]["floor-boundary"]["walls"].__setitem__("f1", 1.5),
            "range",
        ),
        (
            "negative_max_dent",
            lambda d: d["cases"][0]["strategies"]["floor-boundary"].__setitem__("max_dent", -0.1),
            "range",
        ),
    ]
    for _label, mutate, expected_err in bad_mutations:
        mutated = json.loads(json.dumps(original_report))
        mutate(mutated)
        report_path.write_text(json.dumps(mutated, indent=2), encoding="utf8")
        assert_exit_2(
            ["--benchmark", str(tmp_path), "--case", "05", "--compare", str(ref_dir)],
            expected_err,
        )


def test_compare_supports_simultaneous_render_without_modifying_reference_and_full_suite_scope(
    tmp_path: Path, capsys
):
    import pytest

    # Populate all 7 cases so we can test full-suite comparison as well.
    for case in CASES:
        _setup_case_files(tmp_path, case)

    ref_dir = tmp_path / "reference"
    main(["--benchmark", str(tmp_path), "--render", str(ref_dir)])
    capsys.readouterr()
    ref_bytes_before = (ref_dir / "report.json").read_bytes()

    cand_dir = tmp_path / "candidate"
    main(
        [
            "--benchmark",
            str(tmp_path),
            "--compare",
            str(ref_dir),
            "--render",
            str(cand_dir),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "pass"
    assert payload["scope"] == "full"
    assert payload["full_suite"] is True
    assert len(payload["cases"]) == len(CASES)
    assert (cand_dir / "report.json").is_file()
    assert (ref_dir / "report.json").read_bytes() == ref_bytes_before

    # Text full-suite comparison must NOT say "not a full-suite pass".
    main(["--benchmark", str(tmp_path), "--compare", str(ref_dir)])
    text = capsys.readouterr().out
    assert "Full-suite comparison" in text
    assert "not a full-suite pass" not in text

    # Invalid comparison must NOT write --render output.
    bad_ref = tmp_path / "bad_ref"
    bad_ref.mkdir()
    (bad_ref / "report.json").write_text(json.dumps({"version": 999}), encoding="utf8")
    unwritten_cand = tmp_path / "unwritten_cand"
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--benchmark",
                str(tmp_path),
                "--case",
                "05",
                "--compare",
                str(bad_ref),
                "--render",
                str(unwritten_cand),
            ]
        )
    assert exc.value.code == 2
    assert not unwritten_cand.exists()
