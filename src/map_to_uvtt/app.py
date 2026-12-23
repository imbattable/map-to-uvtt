"""FastAPI app: a stateless API over the detectors, plus the static UI.

The browser owns the battlemat and the draft and sends the image with every call.
Launch images stay read-only and separate from the editable drafts.
"""

import asyncio
import io
import secrets
from dataclasses import dataclass
from functools import cached_property
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import numpy as np
from fastapi import (
    FastAPI,
    Form,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from map_to_uvtt.detection import WallStrategy, detect_draft, detect_grid, detect_lights
from map_to_uvtt.export import FEET_PER_SQUARE, ExportBlocked, Target, build_uvtt

STATIC_DIR = Path(__file__).parent / "static"
VERSION = version("map-to-uvtt")
MEDIA_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}

PixelsPerGrid = Annotated[float, Form(gt=0)]


@dataclass(frozen=True)
class Battlemat:
    name: str
    data: bytes
    media_type: str
    width: int
    height: int

    @cached_property
    def rgb(self) -> np.ndarray:
        with Image.open(io.BytesIO(self.data)) as image:
            return np.asarray(image.convert("RGB"))


class ExportFeature(BaseModel):
    points: list[tuple[float, float]]


class ExportPortal(BaseModel):
    bounds: tuple[tuple[float, float], tuple[float, float]]
    closed: bool
    freestanding: bool


class ExportLight(BaseModel):
    position: tuple[float, float]
    range: float = Field(ge=0)
    intensity: float
    color: str
    shadows: bool


class ExportRequest(BaseModel):
    pixels_per_grid: float = Field(gt=0)
    lights: list[ExportLight] = []
    structural_walls: list[ExportFeature]
    object_outlines: list[ExportFeature]
    target: Target = "smoke"
    feet_per_square: int = Field(default=FEET_PER_SQUARE, ge=1)
    baked_lighting: bool = True
    ambient_light: str = Field(default="ffffffff", pattern=r"^[0-9a-fA-F]{8}$")
    outlines_as_walls: bool = False
    portals: list[ExportPortal] = []


def draft_wall(points: list[tuple[float, float]]) -> dict:
    return {"points": [list(p) for p in points], "source": "detector"}


def draft_portal(portal: dict) -> dict:
    return {
        "position": list(portal["position"]),
        "bounds": [list(p) for p in portal["bounds"]],
        "rotation": portal["rotation"],
        "closed": portal["closed"],
        "freestanding": portal["freestanding"],
        "wall_ends": portal["wall_ends"],
        "source": "detector",
    }


def load_battlemat(name: str, data: bytes) -> Battlemat:
    try:
        with Image.open(io.BytesIO(data)) as image:
            fmt = image.format or ""
            width, height = image.size
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Not a readable image file.") from exc
    if fmt not in MEDIA_TYPES:
        raise ValueError("Battlemat must be a PNG, JPG, or WebP image.")
    return Battlemat(name, data, MEDIA_TYPES[fmt], width, height)


def read_battlemat(file: UploadFile) -> Battlemat:
    try:
        return load_battlemat(file.filename or "battlemat", file.file.read())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def detect_wall_layers(
    battlemat: Battlemat, ppg: float, strategy: WallStrategy | None
) -> tuple[dict, WallStrategy, WallStrategy]:
    """Walls, object outlines, and portals in draft form, plus the auto-picked and used strategy."""
    draft = detect_draft(battlemat.rgb, ppg, strategy)
    layers = {
        "structural_walls": [draft_wall(w) for w in draft.editor_walls],
        "object_outlines": [draft_wall(w) for w in draft.object_outlines],
        "portals": [draft_portal(p) for p in draft.portals],
    }
    return layers, draft.auto_strategy, draft.strategy_used


class EditorTabs:
    def __init__(self, close_delay: float, start_timeout: float = 60):
        self.close_delay = close_delay
        self.start_timeout = start_timeout
        self.deadlines: dict[str, asyncio.TimerHandle] = {}
        self.active: dict[str, int] = {}
        self.connected = False
        self.closed = asyncio.Event()
        self.images: dict[str, Battlemat] = {}
        self.identity = secrets.token_hex()

    def register(self, image: Battlemat | None, *, initial: bool = False) -> str:
        key = "" if initial and not image else secrets.token_urlsafe()
        if image:
            self.images[key] = image
        self.deadlines[key] = asyncio.get_running_loop().call_later(
            self.start_timeout, self.expire, key
        )
        return key

    def expire(self, key: str):
        self.deadlines.pop(key)
        self.images.pop(key, None)
        if not self.active and not self.deadlines:
            self.closed.set()

    async def watch(self, socket: WebSocket):
        if socket.headers.get("origin") != f"http://{socket.headers['host']}":
            await socket.close()
            return
        await socket.accept()
        key = socket.query_params.get("tab", "")
        pending = self.deadlines.pop(key, None)
        if pending:
            pending.cancel()
        self.connected = True
        self.active[key] = self.active.get(key, 0) + 1
        try:
            while True:
                await socket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            self.active[key] -= 1
            if not self.active[key]:
                del self.active[key]
                self.deadlines[key] = asyncio.get_running_loop().call_later(
                    self.close_delay, self.expire, key
                )


def create_app(battlemat_path: Path | None = None, tabs: EditorTabs | None = None) -> FastAPI:
    app = FastAPI()

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        if request.method == "POST":
            expected = f"{request.url.scheme}://{request.headers['host']}"
            if any(origin != expected for origin in request.headers.getlist("origin")):
                return JSONResponse({"detail": "Invalid origin."}, status_code=403)
        return await call_next(request)

    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )
    editor = tabs or EditorTabs(15)
    app.websocket("/api/tab")(editor.watch)
    launch = (
        load_battlemat(battlemat_path.name, battlemat_path.read_bytes())
        if battlemat_path is not None
        else None
    )

    @app.get("/api/instance")
    async def instance():
        return {"version": VERSION, "identity": editor.identity}

    @app.post("/api/launch")
    async def new_launch(request: Request, name: str | None = None):
        if request.headers.get("x-map-to-uvtt-instance") != editor.identity:
            raise HTTPException(403, "Invalid editor instance.")
        try:
            image = (
                await asyncio.to_thread(load_battlemat, name, await request.body())
                if name
                else None
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"id": editor.register(image)}

    @app.get("/api/launch")
    def get_launch(tab: str | None = None) -> dict:
        image = editor.images.get(tab) if tab else launch
        return {"open": True, "name": image.name} if image else {"open": False}

    @app.get("/api/launch/image")
    def get_launch_image(tab: str | None = None) -> Response:
        image = editor.images.get(tab) if tab else launch
        if image is None:
            raise HTTPException(status_code=404, detail="No battlemat was given at launch.")
        return Response(image.data, media_type=image.media_type)

    @app.post("/api/grid")
    def grid(file: UploadFile) -> dict:
        battlemat = read_battlemat(file)
        with Image.open(io.BytesIO(battlemat.data)) as image:
            top, runners_up = detect_grid(image)
        return {
            "width": battlemat.width,
            "height": battlemat.height,
            "size": top,
            "runnersUp": runners_up,
        }

    @app.post("/api/detect")
    def detect(
        file: UploadFile,
        pixels_per_grid: PixelsPerGrid,
        wall_strategy: Annotated[WallStrategy | None, Form()] = None,
    ) -> dict:
        battlemat = read_battlemat(file)
        layers, auto, used = detect_wall_layers(battlemat, pixels_per_grid, wall_strategy)
        return {
            **layers,
            "lights": detect_lights(battlemat.rgb, pixels_per_grid),
            "auto_strategy": auto,
            "strategy_used": used,
        }

    @app.post("/api/redetect-walls")
    def redetect_walls(
        file: UploadFile,
        pixels_per_grid: PixelsPerGrid,
        wall_strategy: Annotated[WallStrategy, Form()],
    ) -> dict:
        battlemat = read_battlemat(file)
        layers, _, used = detect_wall_layers(battlemat, pixels_per_grid, wall_strategy)
        return {**layers, "strategy_used": used}

    @app.post("/api/export")
    def export(file: UploadFile, draft: Annotated[str, Form()]) -> dict:
        try:
            request = ExportRequest.model_validate_json(draft)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors(include_url=False)) from exc
        battlemat = read_battlemat(file)
        try:
            result = build_uvtt(
                image_data=battlemat.data,
                width=battlemat.width,
                height=battlemat.height,
                pixels_per_grid=request.pixels_per_grid,
                structural_walls=[[list(p) for p in w.points] for w in request.structural_walls],
                object_outlines=[[list(p) for p in o.points] for o in request.object_outlines],
                outlines_as_walls=request.outlines_as_walls,
                portals=[p.model_dump() for p in request.portals],
                lights=[light.model_dump() for light in request.lights],
                target=request.target,
                feet_per_square=request.feet_per_square,
                baked_lighting=request.baked_lighting,
                ambient_light=request.ambient_light.lower(),
            )
        except ExportBlocked as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"file": result.file, "report": result.report}

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/", StaticFiles(directory=STATIC_DIR), name="static")
    return app
