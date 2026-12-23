import io

import pytest
from api_client import client, post_grid
from fastapi.testclient import TestClient
from PIL import Image

from map_to_uvtt.app import create_app


def make_image(fmt: str, size: tuple[int, int] = (64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "tan").save(buf, format=fmt)
    return buf.getvalue()


def test_nothing_to_launch_without_a_path():
    api = client()
    assert api.get("/api/launch").json() == {"open": False}
    assert api.get("/api/launch/image").status_code == 404


@pytest.mark.parametrize(("fmt", "name"), [("PNG", "a.png"), ("JPEG", "a.jpg"), ("WEBP", "a.webp")])
def test_grid_call_accepts_each_format_and_reports_pixel_size(fmt: str, name: str):
    resp = post_grid(make_image(fmt), name)
    assert resp.status_code == 200
    assert resp.json()["width"] == 64
    assert resp.json()["height"] == 48


def test_grid_call_rejects_non_image():
    resp = post_grid(b"not an image", "a.png")
    assert resp.status_code == 400


def test_grid_call_rejects_unsupported_format():
    assert post_grid(make_image("GIF"), "a.gif").status_code == 400


def test_server_keeps_no_battlemat_between_calls():
    api = client()
    api.post("/api/grid", files={"file": ("a.png", make_image("PNG"))})
    assert api.get("/api/launch").json() == {"open": False}


def test_cli_path_is_offered_for_launch(tmp_path):
    path = tmp_path / "mat.png"
    path.write_bytes(make_image("PNG", (30, 20)))
    api = TestClient(create_app(path))
    assert api.get("/api/launch").json() == {"open": True, "name": "mat.png"}
    image = api.get("/api/launch/image")
    assert image.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(image.content)).size == (30, 20)


def test_serves_ui():
    assert "<canvas" in client().get("/").text
