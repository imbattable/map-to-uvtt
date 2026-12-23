"""Calls to the stateless API: every request carries the battlemat image."""

import io
import json

from fastapi.testclient import TestClient
from httpx import Response
from PIL import Image

from map_to_uvtt.app import create_app


def png(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def client() -> TestClient:
    return TestClient(create_app())


def post_grid(data: bytes, name: str = "m.png") -> Response:
    return client().post("/api/grid", files={"file": (name, data)})


def post_detect(data: bytes, pixels_per_grid: float, **form: str) -> Response:
    return client().post(
        "/api/detect",
        files={"file": ("m.png", data)},
        data={"pixels_per_grid": str(pixels_per_grid), **form},
    )


def post_redetect(data: bytes, pixels_per_grid: float, wall_strategy: str) -> Response:
    return client().post(
        "/api/redetect-walls",
        files={"file": ("m.png", data)},
        data={"pixels_per_grid": str(pixels_per_grid), "wall_strategy": wall_strategy},
    )


def post_export(data: bytes, draft: dict) -> Response:
    return client().post(
        "/api/export", files={"file": ("m.png", data)}, data={"draft": json.dumps(draft)}
    )
