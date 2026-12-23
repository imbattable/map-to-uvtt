import base64
import io
import struct
import zlib

import pytest
from api_client import client, post_detect, post_export, post_grid, post_redetect
from PIL import Image

from map_to_uvtt import battlemat
from map_to_uvtt.battlemat import load_battlemat

DRAFT = {
    "pixels_per_grid": 50,
    "structural_walls": [{"points": [[1, 1], [2, 2]]}],
    "object_outlines": [],
}


def large_png_header(width, height):
    # Only the dimensions matter. Do not allocate a 200 MP image for this test.
    header = b"IHDR" + struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\r"
        + header
        + struct.pack(">I", zlib.crc32(header))
        + b"\0\0\0\0IDAT"
    )


def test_rejects_too_many_pixels_before_decode():
    with pytest.raises(ValueError, match="100 megapixels"):
        load_battlemat("mat.png", large_png_header(10001, 10000))


def test_grid_explains_pillow_decompression_bomb():
    response = post_grid(large_png_header(20000, 10000))
    assert response.status_code == 400
    assert "100 megapixels" in response.json()["detail"]


def test_rejects_an_edge_too_long_for_webp():
    with pytest.raises(ValueError, match="16,383"):
        load_battlemat("mat.png", large_png_header(16384, 200))


def test_export_rejects_wide_jpeg_instead_of_failing_to_encode_webp():
    buf = io.BytesIO()
    Image.new("RGB", (17000, 200)).save(buf, "JPEG")
    response = post_export(buf.getvalue(), DRAFT)
    assert response.status_code == 400
    assert "16,383" in response.json()["detail"]


def test_rejects_wrong_format_despite_png_name():
    buf = io.BytesIO()
    Image.new("RGB", (40, 40)).save(buf, "GIF")
    with pytest.raises(battlemat.InvalidBattlemat, match="Save .* as PNG, JPG, or WebP"):
        load_battlemat("mat.png", buf.getvalue())


def test_rejects_more_than_100_mb_before_decode():
    with pytest.raises(ValueError, match="100 MB"):
        load_battlemat("mat.png", bytes(100_000_001))


def test_upload_and_second_launch_apply_the_same_byte_limit(monkeypatch):
    data = rotated_jpeg()
    monkeypatch.setattr(battlemat, "MAX_BYTES", len(data) - 1)
    api = client()
    second = api.post(
        "/api/launch?name=mat.jpg",
        headers={"X-Map-To-Uvtt-Instance": api.get("/api/instance").json()["identity"]},
        content=data,
    )
    for response in (post_grid(data), second):
        assert response.status_code == 400
        assert "100 MB" in response.json()["detail"]


@pytest.mark.parametrize("ppg", [float("inf"), float("nan"), 0, 401])
def test_detection_requires_a_finite_grid_that_fits(ppg):
    response = post_detect(rotated_jpeg(), ppg)
    assert response.status_code == 400
    assert "grid" in response.json()["detail"]


def test_redetect_requires_a_full_grid_cell():
    response = post_redetect(rotated_jpeg(), 401, "paired-edges")
    assert response.status_code == 400


@pytest.mark.parametrize("ppg", [0.4, 1, 1e-320])
def test_export_rejects_grids_that_would_overflow_detection(ppg):
    response = post_export(rotated_jpeg(), {**DRAFT, "pixels_per_grid": ppg})
    assert response.status_code == 400
    assert "grid" in response.json()["detail"]


def test_export_rejects_a_grid_that_rounds_to_zero_even_on_a_small_image():
    buf = io.BytesIO()
    Image.new("RGB", (40, 40)).save(buf, "PNG")
    response = post_export(buf.getvalue(), {**DRAFT, "pixels_per_grid": 0.4})
    assert response.status_code == 400


def rotated_jpeg() -> bytes:
    image = Image.new("RGB", (600, 400), "black")
    image.paste("white", (0, 0, 300, 400))
    exif = Image.Exif()
    exif[274] = 6
    buf = io.BytesIO()
    image.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def test_exif_rotation_moves_the_left_half_to_the_top_for_detection():
    mat = load_battlemat("map.jpg", rotated_jpeg())
    assert (mat.width, mat.height) == (400, 600)
    assert mat.rgb[50, 50, 0] > 240
    assert mat.rgb[550, 50, 0] < 10


def test_grid_and_export_use_the_displayed_orientation():
    data = rotated_jpeg()
    grid = post_grid(data).json()
    assert (grid["width"], grid["height"]) == (400, 600)
    uvtt = post_export(data, DRAFT).json()["file"]
    assert uvtt["resolution"]["map_size"] == {"x": 8, "y": 12}
    with Image.open(io.BytesIO(base64.b64decode(uvtt["image"]))) as image:
        assert image.size == (400, 600)
        assert image.getexif().get(274, 1) == 1
