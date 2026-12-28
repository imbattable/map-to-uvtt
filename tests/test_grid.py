import numpy as np
import pytest
from api_client import client, png, post_grid
from PIL import Image

from map_to_uvtt.detection import detect_grid


def gridded(width: int, height: int, size: int, textured: bool = False) -> Image.Image:
    rng = np.random.default_rng(1)
    pixels = np.full((height, width, 3), 200, dtype=np.uint8)
    if textured:
        pixels = np.clip(pixels + rng.integers(-12, 12, pixels.shape), 0, 255).astype(np.uint8)
    pixels[:, ::size] = 20
    pixels[::size, :] = 20
    return Image.fromarray(pixels)


def test_detects_grid_size_and_runners_up():
    top, runners_up = detect_grid(gridded(600, 400, 50))
    assert top == 50
    assert 0 < len(runners_up) <= 3
    assert 50 not in runners_up
    assert all(600 % size == 0 and 400 % size == 0 and size >= 50 for size in runners_up)


def test_detects_larger_grid_on_textured_image():
    top, _ = detect_grid(gridded(1200, 900, 100, textured=True))
    assert top == 100


def test_detects_grid_over_repeated_pixels_of_upscaled_art():
    pixels = np.random.default_rng(1).integers(116, 164, (216, 288), dtype=np.uint8)
    pixels[:, ::18] = pixels[::18, :] = 60
    image = Image.fromarray(pixels).resize((2016, 1512), Image.Resampling.NEAREST)
    top, runners_up = detect_grid(image)
    assert top == 126
    assert 63 in runners_up


def test_preserves_smaller_grid_when_alternate_lines_are_slightly_lighter():
    pixels = np.random.default_rng(1).integers(116, 164, (216, 288), dtype=np.uint8)
    pixels[:, ::9] = pixels[::9, :] = 70
    pixels[:, ::18] = pixels[::18, :] = 60
    image = Image.fromarray(pixels).resize((2016, 1512), Image.Resampling.NEAREST)
    top, runners_up = detect_grid(image)
    assert top == 63
    assert 126 in runners_up


@pytest.mark.parametrize(("pitch", "start"), [(50, 0), (64, 64), (70, 0)])
def test_drawn_grid_takes_priority_over_two_cell_checkerboard(pitch, start):
    tile = np.arange(12 * pitch) // (2 * pitch)
    pixels = np.where((tile[:, None] + tile) % 2, 160, 200).astype(np.uint8)
    pixels[start::pitch, :] = pixels[:, start::pitch] = 20

    top, _ = detect_grid(Image.fromarray(pixels))
    assert top == pitch


def test_gridless_image_returns_smallest_tiling_size():
    top, runners_up = detect_grid(Image.new("RGB", (600, 400), "tan"))
    assert top == 50
    assert 50 not in runners_up


def test_image_that_tiles_no_size_has_no_detected_size():
    assert detect_grid(Image.new("RGB", (97, 89), "tan")) == (None, [])


def test_grid_api_returns_top_size_and_runner_ups_without_confidence():
    resp = post_grid(png(gridded(600, 400, 50)))
    assert resp.status_code == 200
    detected = resp.json()
    assert set(detected) == {"width", "height", "size", "runnersUp"}
    assert detected["size"] == 50
    assert 0 < len(detected["runnersUp"]) <= 3


def test_grid_api_offers_faint_grid_when_every_second_line_is_heavier():
    pixels = np.full((1536, 1536), 200, dtype=np.uint8)
    pixels[::64, :] = pixels[:, ::64] = 180
    pixels[::128, :] = pixels[:, ::128] = 20

    detected = post_grid(png(Image.fromarray(pixels))).json()
    choices = [detected["size"], *detected["runnersUp"]]
    assert len(choices) == 4
    assert 64 in choices


def test_grid_api_requires_an_image():
    assert client().post("/api/grid").status_code == 422


def test_filename_dimensions_must_fit_both_axes_of_a_gridless_map():
    data = png(Image.new("RGB", (800, 600), "tan"))
    assert post_grid(data, "Lodge - 8x6.jpg").json()["size"] == 100
    assert post_grid(data, "Lodge - 8x5.jpg").json()["size"] == 50
    assert post_grid(png(gridded(800, 600, 50)), "8x6.png").json()["size"] == 50
    thick = np.full((600, 800), 200, dtype=np.uint8)
    for offset in range(6):
        thick[offset::50, :] = thick[:, offset::50] = 20
    assert post_grid(png(Image.fromarray(thick)), "8x6.png").json()["size"] == 50
