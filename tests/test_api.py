import io
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from api_client import client, post_detect, post_grid
from fastapi.testclient import TestClient
from PIL import Image

from map_to_uvtt.app import create_app, detect_draft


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


@pytest.mark.parametrize("route", ["grid", "detect", "redetect-walls", "export", "launch"])
def test_foreign_origin_is_rejected_before_post_processing(route):
    api = client()
    response = api.post(
        f"/api/{route}",
        headers={
            "Origin": "https://evil.example",
            "X-Map-To-Uvtt-Instance": api.get("/api/instance").json()["identity"],
        },
        files={"file": ("a.png", make_image("PNG"))},
    )
    assert response.status_code == 403


def test_detect_accepts_a_battlemat_smaller_than_one_grid_square():
    response = post_detect(make_image("PNG", (200, 200)), pixels_per_grid=400)
    assert response.status_code == 200
    assert response.json()["structural_walls"] == []


def test_instance_responds_during_detection(monkeypatch):
    started, resume = Event(), Event()

    def paused_detection(*args):
        started.set()
        assert resume.wait(5)
        return detect_draft(*args)

    monkeypatch.setattr("map_to_uvtt.app.detect_draft", paused_detection)
    with client() as api, ThreadPoolExecutor() as pool:
        detection = pool.submit(
            api.post,
            "/api/detect",
            files={"file": ("a.png", make_image("PNG", (200, 200)))},
            data={"pixels_per_grid": "40"},
        )
        try:
            assert started.wait(5)
            assert api.get("/api/instance").json()["identity"]
        finally:
            resume.set()
        assert detection.result().status_code == 200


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
