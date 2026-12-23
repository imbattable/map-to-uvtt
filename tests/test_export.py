import base64
import io
import math
from typing import Literal

import pytest
from api_client import post_export
from PIL import Image

from map_to_uvtt import export as export_module
from map_to_uvtt.battlemat import load_battlemat
from map_to_uvtt.export import ExportBlocked, build_uvtt

WALL = [[1, 1], [5, 1], [5, 4]]


def image_bytes(fmt: str, size: tuple[int, int] = (400, 300)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "tan").save(buf, format=fmt)
    return buf.getvalue()


def build(
    walls=None, outlines=None, ppg: float = 50, fmt="PNG", size=(400, 300), data=None, portals=()
):
    data = data if data is not None else image_bytes(fmt, size)
    return build_uvtt(
        battlemat=load_battlemat("mat", data),
        pixels_per_grid=ppg,
        structural_walls=[WALL] if walls is None else walls,
        object_outlines=outlines or [],
        portals=portals,
    )


def test_format_resolution_and_environment():
    uvtt = build().file
    assert uvtt["format"] == 0.3
    assert uvtt["resolution"] == {
        "map_origin": {"x": 0, "y": 0},
        "map_size": {"x": 8, "y": 6},
        "pixels_per_grid": 50,
    }
    assert uvtt["environment"] == {"baked_lighting": True, "ambient_light": "ffffffff"}


def test_map_size_may_be_a_float():
    uvtt = build(ppg=64, size=(400, 300)).file
    assert uvtt["resolution"]["map_size"] == {"x": 6.25, "y": 4.6875}


def test_every_array_present_and_empty_where_unused():
    uvtt = build().file
    assert uvtt["objects_line_of_sight"] == []
    assert uvtt["portals"] == []
    assert uvtt["lights"] == []
    assert uvtt["line_of_sight"] == [[{"x": 1, "y": 1}, {"x": 5, "y": 1}, {"x": 5, "y": 4}]]


def test_object_outlines_go_to_objects_line_of_sight():
    uvtt = build(outlines=[[[2, 2], [3, 2], [3, 3], [2, 2]]]).file
    assert len(uvtt["objects_line_of_sight"]) == 1
    assert len(uvtt["line_of_sight"]) == 1


def test_features_are_clipped_to_the_map_rectangle():
    result = build(walls=[[[-2, 1], [4, 1]], [[1, 1], [20, 1]], [[1, 2], [2, 2]]])
    for line in result.file["line_of_sight"]:
        for p in line:
            assert 0 <= p["x"] <= 8 and 0 <= p["y"] <= 6
    assert result.file["line_of_sight"][0] == [{"x": 0, "y": 1}, {"x": 4, "y": 1}]
    assert result.report["fixes"] == [{"fix": "features clipped to the map rectangle", "count": 2}]


def test_feature_wholly_outside_is_dropped_and_counted():
    result = build(walls=[WALL, [[-5, -5], [-1, -1]]])
    assert len(result.file["line_of_sight"]) == 1
    assert result.report["fixes"][0]["count"] == 1


def test_clipping_a_polyline_that_leaves_and_reenters_splits_it():
    result = build(walls=[[[1, 1], [9, 1], [9, 2], [1, 2]]])
    assert len(result.file["line_of_sight"]) == 2


def test_clipping_preserves_a_shared_fractional_point_exactly():
    result = build(walls=[[[9, 1], [0.1, 1], [1, 2]]])
    assert result.file["line_of_sight"] == [
        [{"x": 8, "y": 1}, {"x": 0.1, "y": 1}, {"x": 1, "y": 2}]
    ]


def test_png_and_webp_embedded_byte_for_byte():
    for fmt in ("PNG", "WEBP"):
        data = image_bytes(fmt)
        embedded = base64.b64decode(build(data=data).file["image"])
        assert embedded == data


def test_jpeg_is_reencoded_to_webp():
    embedded = base64.b64decode(build(data=image_bytes("JPEG")).file["image"])
    with Image.open(io.BytesIO(embedded)) as image:
        assert image.format == "WEBP"
        assert image.size == (400, 300)


def test_no_walls_at_all_blocks_with_a_reason():
    with pytest.raises(ExportBlocked, match="no walls"):
        build(walls=[], outlines=[])


def test_object_outlines_alone_do_not_block():
    assert build(walls=[], outlines=[[[2, 2], [3, 2]]]).file["objects_line_of_sight"]


def test_wall_clipped_away_entirely_counts_as_no_walls():
    with pytest.raises(ExportBlocked):
        build(walls=[[[-5, -5], [-1, -1]]])


def test_summary_counts():
    result = build(outlines=[[[2, 2], [3, 2]], [[3, 3], [4, 3]]])
    assert result.report["counts"] == {
        "walls": 1,
        "object_outlines": 2,
        "doors": 0,
        "windows": 0,
        "lights": 0,
    }
    assert result.report["warnings"] == []


def test_size_warnings_never_block(monkeypatch):
    monkeypatch.setattr(export_module, "MAX_BYTES", 10)
    monkeypatch.setattr(export_module, "MAX_PIXELS", 100)
    monkeypatch.setattr(export_module, "MAX_EDGE", 100)
    warnings = build().report["warnings"]
    assert len(warnings) == 3
    assert any("MB" in w for w in warnings)
    assert any("MP" in w for w in warnings)
    assert any("px" in w for w in warnings)


def test_non_integer_grid_is_rounded_and_reported():
    result = build(ppg=49.6)
    assert result.file["resolution"]["pixels_per_grid"] == 50
    assert any("pixels per grid" in f["fix"] for f in result.report["fixes"])


def test_export_endpoint_returns_file_and_report():
    resp = post_export(
        image_bytes("PNG"),
        {"pixels_per_grid": 50, "structural_walls": [{"points": WALL}], "object_outlines": []},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["file"]["format"] == 0.3
    assert body["report"]["counts"]["walls"] == 1
    assert any("ambient" in n.lower() for n in body["report"]["notes"])


def test_portals_are_written_with_two_point_bounds_and_counted():
    door = {"bounds": [[1, 1], [2, 1]], "rotation": 0, "closed": True, "freestanding": False}
    window = {"bounds": [[5, 2], [5, 3]], "rotation": 0, "closed": False, "freestanding": True}
    result = build(portals=[door, window])
    assert result.file["portals"] == [
        {
            "position": {"x": 1.5, "y": 1},
            "bounds": [{"x": 1, "y": 1}, {"x": 2, "y": 1}],
            "rotation": 0,
            "closed": True,
            "freestanding": False,
        },
        {
            "position": {"x": 5, "y": 2.5},
            "bounds": [{"x": 5, "y": 2}, {"x": 5, "y": 3}],
            "rotation": pytest.approx(math.pi / 2),
            "closed": False,
            "freestanding": True,
        },
    ]
    assert result.report["counts"]["doors"] == 1
    assert result.report["counts"]["windows"] == 1


def test_portal_rotation_is_derived_from_its_ends_not_the_sent_value():
    diagonal = {"bounds": [[1, 1], [3, 3]], "rotation": 0, "closed": True, "freestanding": True}
    reversed_ = {"bounds": [[4, 2], [2, 2]], "rotation": 0, "closed": True, "freestanding": True}
    result = build(portals=[diagonal, reversed_])
    assert result.file["portals"][0]["rotation"] == pytest.approx(math.pi / 4)
    assert result.file["portals"][1]["rotation"] == pytest.approx(math.pi)


def test_smoke_windows_note_counts_windows_and_only_appears_with_windows():
    door = {"bounds": [[1, 1], [2, 1]], "rotation": 0, "closed": True, "freestanding": False}
    window = {"bounds": [[5, 2], [5, 3]], "rotation": 0, "closed": False, "freestanding": False}
    window2 = {**window, "bounds": [[6, 2], [6, 3]]}

    def notes(portals, target: Literal["smoke", "foundry"] = "smoke"):
        return build_uvtt(
            battlemat=load_battlemat("mat", image_bytes("PNG")),
            pixels_per_grid=50,
            structural_walls=[WALL],
            object_outlines=[],
            portals=portals,
            target=target,
        ).report["notes"]

    assert "2 windows will import as open doors; use *Enable Window*" in notes(
        [door, window, window2]
    )
    assert "1 window will import as an open door; use *Enable Window*" in notes([door, window])
    assert not any("Enable Window" in n for n in notes([door]))
    assert not any("Enable Window" in n for n in notes([door, window], "foundry"))


def test_portal_is_clipped_to_the_map_and_dropped_when_outside():
    straddling = {"bounds": [[7, 1], [9, 1]], "rotation": 0, "closed": True, "freestanding": True}
    outside = {"bounds": [[9, 1], [10, 1]], "rotation": 0, "closed": True, "freestanding": True}
    result = build(portals=[straddling, outside])
    assert [p["bounds"][1] for p in result.file["portals"]] == [{"x": 8, "y": 1}]
    assert result.report["counts"]["doors"] == 1
    assert {"fix": "features clipped to the map rectangle", "count": 2} in result.report["fixes"]


def test_export_endpoint_accepts_portals():
    portal = {
        "bounds": [[1, 1], [2, 1]],
        "rotation": 0,
        "closed": True,
        "freestanding": False,
    }
    resp = post_export(
        image_bytes("PNG"),
        {
            "pixels_per_grid": 50,
            "structural_walls": [{"points": WALL}],
            "object_outlines": [],
            "portals": [portal],
        },
    )
    assert resp.json()["report"]["counts"]["doors"] == 1


def test_export_endpoint_blocks_without_walls():
    resp = post_export(
        image_bytes("PNG"),
        {"pixels_per_grid": 50, "structural_walls": [], "object_outlines": []},
    )
    assert resp.status_code == 422
    assert "no walls" in resp.json()["detail"]


OUTLINE = [[2, 2], [3, 2], [3, 3], [2, 2]]


def export_with(**extra):
    resp = post_export(
        image_bytes("PNG"),
        {
            "pixels_per_grid": 50,
            "structural_walls": [{"points": WALL}],
            "object_outlines": [{"points": OUTLINE}],
            **extra,
        },
    )
    assert resp.status_code == 200
    return resp.json()


def test_outlines_stay_on_their_own_layer_by_default():
    body = export_with()
    assert len(body["file"]["line_of_sight"]) == 1
    assert len(body["file"]["objects_line_of_sight"]) == 1


def test_opt_in_exports_outlines_as_structural_walls():
    body = export_with(outlines_as_walls=True)
    assert len(body["file"]["line_of_sight"]) == 2
    assert body["file"]["objects_line_of_sight"] == []
    assert body["report"]["counts"] == {
        **body["report"]["counts"],
        "walls": 2,
        "object_outlines": 0,
    }


def test_opt_in_with_only_outlines_is_not_blocked():
    resp = post_export(
        image_bytes("PNG"),
        {
            "pixels_per_grid": 50,
            "structural_walls": [],
            "object_outlines": [{"points": OUTLINE}],
            "outlines_as_walls": True,
        },
    )
    assert resp.status_code == 200
    assert len(resp.json()["file"]["line_of_sight"]) == 1
