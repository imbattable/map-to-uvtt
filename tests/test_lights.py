import io

import pytest
from api_client import png, post_detect, post_export
from PIL import Image, ImageDraw

from map_to_uvtt.battlemat import load_battlemat
from map_to_uvtt.export import build_uvtt

PPG = 40
WALL = [[1, 1], [5, 1], [5, 4]]


def flame_room(flame_color=(255, 200, 40), radius=5) -> bytes:
    """10x10 squares of stone floor with one flame centred on (4.5, 3.5) grid units."""
    image = Image.new("RGB", (400, 400), (110, 110, 118))
    x, y = 180, 140
    ImageDraw.Draw(image).ellipse((x - radius, y - radius, x + radius, y + radius), flame_color)
    return png(image)


def detect(data: bytes) -> dict:
    resp = post_detect(data, PPG)
    assert resp.status_code == 200, resp.text
    return resp.json()


def export(lights, **extra):
    return build_uvtt(
        battlemat=load_battlemat("mat", png(Image.new("RGB", (400, 300), "tan"))),
        pixels_per_grid=50,
        structural_walls=[WALL],
        object_outlines=[],
        lights=lights,
        **extra,
    )


def light(**over):
    return {
        "position": [3, 2],
        "range": 8,
        "intensity": 1,
        "color": "ffffb450",
        "shadows": True,
    } | over


def test_flame_is_detected_with_the_default_attributes():
    lights = detect(flame_room())["lights"]
    assert len(lights) == 1
    found = lights[0]
    assert abs(found["position"][0] - 4.5) < 0.2
    assert abs(found["position"][1] - 3.5) < 0.2
    assert found["range"] == 8
    assert found["intensity"] == 1
    assert found["color"] == "ffffb450"
    assert found["shadows"] is True


def test_blob_size_and_colour_do_not_change_the_defaults():
    small = detect(flame_room((255, 140, 20), radius=3))["lights"]
    big = detect(flame_room((255, 235, 60), radius=8))["lights"]
    assert len(small) == len(big) == 1
    assert small[0]["color"] == big[0]["color"] == "ffffb450"
    assert small[0]["range"] == big[0]["range"] == 8


def test_plain_floor_has_no_lights():
    assert detect(png(Image.new("RGB", (400, 400), (110, 110, 118))))["lights"] == []


def test_warm_paint_beside_a_flame_is_not_a_second_light():
    room = Image.open(io.BytesIO(flame_room()))
    ImageDraw.Draw(room).ellipse((215, 135, 225, 145), (230, 160, 40))
    assert [light["position"] for light in detect(png(room))["lights"]] == [[4.5, 3.5]]


def test_thin_gilt_strokes_are_not_flames_even_when_just_as_bright():
    gold = (255, 225, 100)
    room = Image.open(io.BytesIO(flame_room(gold)))
    draw = ImageDraw.Draw(room)
    draw.line((220, 132, 220, 148), gold, width=3)
    draw.line((214, 137, 226, 137), gold, width=3)
    draw.line((260, 132, 260, 148), gold, width=3)
    assert [light["position"] for light in detect(png(room))["lights"]] == [[4.5, 3.5]]


def test_small_saturated_flame_with_a_softer_rim_still_counts():
    room = Image.open(io.BytesIO(flame_room((225, 140, 25), radius=2)))
    ImageDraw.Draw(room).ellipse((179, 139, 181, 141), (250, 195, 15))
    assert [light["position"] for light in detect(png(room))["lights"]] == [[4.5, 3.5]]


def test_small_flame_with_a_pale_centre_and_saturated_rim():
    room = Image.open(io.BytesIO(flame_room((226, 140, 30), radius=2)))
    draw = ImageDraw.Draw(room)
    draw.line((179, 140, 181, 140), (248, 180, 45))
    draw.point((180, 140), (248, 192, 84))
    assert [light["position"] for light in detect(png(room))["lights"]] == [[4.5, 3.5]]


@pytest.mark.parametrize("color,radius", [((255, 225, 100), 5), ((255, 140, 20), 3)])
def test_white_hot_flame_beside_a_white_decoration(color, radius):
    room = Image.open(io.BytesIO(flame_room(color, radius)))
    draw = ImageDraw.Draw(room)
    draw.ellipse((179, 139, 181, 141), (255, 255, 240))
    draw.ellipse((215, 135, 225, 145), (255, 255, 240))
    assert [light["position"] for light in detect(png(room))["lights"]] == [[4.5, 3.5]]


def test_default_flame_exports_with_range_40():
    file = export([light()]).file
    assert file["lights"] == [
        {
            "position": {"x": 3, "y": 2},
            "range": 40,
            "intensity": 1,
            "color": "ffffb450",
            "shadows": True,
        }
    ]


def test_colour_is_written_as_ffrrggbb():
    for given in ("ff112233", "#112233", "112233", "FF112233"):
        assert export([light(color=given)]).file["lights"][0]["color"] == "ff112233"


def test_range_is_squares_times_feet_per_square_rounded_and_reported():
    result = export([light(range=8.3), light(range=2)])
    assert [entry["range"] for entry in result.file["lights"]] == [42, 10]
    assert {"fix": "light range rounded to a whole number of feet", "count": 1} in (
        result.report["fixes"]
    )
    assert result.report["counts"]["lights"] == 2


def test_whole_feet_ranges_report_no_rounding():
    assert export([light()]).report["fixes"] == []


def test_foundry_exports_range_in_squares():
    assert export([light()], target="foundry").file["lights"][0]["range"] == 8


def test_foundry_range_is_not_rounded_or_reported():
    result = export([light(range=8.3)], target="foundry")
    assert result.file["lights"][0]["range"] == 8.3
    assert result.report["fixes"] == []


def test_feet_per_square_changes_the_smoke_range():
    assert export([light()], feet_per_square=10).file["lights"][0]["range"] == 80


def test_target_changes_nothing_else_in_the_file():
    smoke = export([light()], target="smoke").file
    foundry = export([light()], target="foundry").file
    smoke["lights"][0].pop("range")
    foundry["lights"][0].pop("range")
    assert smoke == foundry


def test_notes_per_target():
    smoke = export([light()], target="smoke").report["notes"]
    foundry = export([light()], target="foundry").report["notes"]
    assert any("Ambient light is not read" in note for note in smoke + foundry)
    assert not any("untested" in note for note in smoke)
    assert "Foundry import is untested." in foundry
    assert not any("Enable Window" in note for note in smoke + foundry)


def test_ambient_setting_is_written_to_environment():
    file = export([], baked_lighting=False, ambient_light="ff102030").file
    assert file["environment"] == {"baked_lighting": False, "ambient_light": "ff102030"}


def test_api_export_takes_target_feet_per_square_and_ambient():
    body = {
        "pixels_per_grid": PPG,
        "structural_walls": [{"points": WALL}],
        "object_outlines": [],
        "lights": [light()],
        "target": "foundry",
        "feet_per_square": 10,
        "baked_lighting": False,
        "ambient_light": "ff102030",
    }
    result = post_export(flame_room(), body).json()
    assert result["file"]["lights"][0]["range"] == 8
    assert result["file"]["environment"] == {"baked_lighting": False, "ambient_light": "ff102030"}
    assert "Foundry import is untested." in result["report"]["notes"]
