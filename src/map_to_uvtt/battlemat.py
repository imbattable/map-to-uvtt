"""Read a battlemat in the orientation shown by the browser."""

import io
import math
from collections.abc import AsyncIterable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import BinaryIO

import numpy as np
from PIL import Image, ImageOps

from map_to_uvtt.detection.common import MAX_WORK_PPG

MEDIA_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
MAX_PIXELS = 100_000_000
MAX_BYTES = 100_000_000
PIXEL_LIMIT = "Use a battlemat of at most 100 megapixels."


class InvalidBattlemat(ValueError):
    """A battlemat or grid that the GM must change."""


def check_byte_count(size: int) -> None:
    if size > MAX_BYTES:
        raise InvalidBattlemat("Use a battlemat file of at most 100 MB.")


def read_file(file: BinaryIO) -> bytes:
    data = file.read(MAX_BYTES + 1)
    check_byte_count(len(data))
    return data


def read_path(path: Path) -> bytes:
    with path.open("rb") as file:
        return read_file(file)


async def read_stream(chunks: AsyncIterable[bytes]) -> bytes:
    buf = io.BytesIO()
    async for chunk in chunks:
        check_byte_count(buf.tell() + len(chunk))
        buf.write(chunk)
    return buf.getvalue()


@dataclass(frozen=True)
class LaunchImage:
    name: str
    data: bytes
    media_type: str


@dataclass(frozen=True)
class Battlemat:
    source: LaunchImage
    image: Image.Image
    rotated: bool

    @property
    def width(self) -> int:
        return self.image.width

    @property
    def height(self) -> int:
        return self.image.height

    @cached_property
    def rgb(self) -> np.ndarray:
        return np.asarray(self.image.convert("RGB"))

    def validate_grid(self, ppg: float) -> None:
        if not math.isfinite(ppg) or ppg <= 0:
            raise InvalidBattlemat("Enter a positive, finite grid size in pixels.")
        if ppg > min(self.image.size):
            raise InvalidBattlemat("Choose a smaller grid so at least one square fits.")
        # Match OpenCV's rounded dimensions at the largest detector resolution.
        scale = MAX_WORK_PPG / ppg
        if (
            not math.isfinite(scale * max(self.image.size))
            or round(self.width * scale) * round(self.height * scale) > MAX_PIXELS
        ):
            raise InvalidBattlemat("Increase the grid size. Detection allows up to 100 megapixels.")

    def export_grid(self, ppg: float) -> int:
        self.validate_grid(ppg)
        if not round(ppg):
            raise InvalidBattlemat("Increase the grid size so it does not round to zero pixels.")
        return round(ppg)

    def embedded_image(self) -> bytes:
        if self.source.media_type == "image/jpeg":
            buf = io.BytesIO()
            self.image.convert("RGB").save(buf, format="WEBP", quality=90)
            return buf.getvalue()
        if not self.rotated:
            return self.source.data
        buf = io.BytesIO()
        self.image.save(buf, format="PNG")
        return buf.getvalue()


def load_battlemat(name: str, data: bytes) -> Battlemat:
    check_byte_count(len(data))
    try:
        with Image.open(io.BytesIO(data)) as image:
            fmt = image.format or ""
            if fmt not in MEDIA_TYPES:
                raise InvalidBattlemat("Save the battlemat as PNG, JPG, or WebP.")
            if image.width * image.height > MAX_PIXELS:
                raise InvalidBattlemat(PIXEL_LIMIT)
            if max(image.size) > 16_383:
                raise InvalidBattlemat("Use a battlemat no wider or taller than 16,383 pixels.")
            image.load()
            rotated = image.getexif().get(274) in range(2, 9)
            if rotated:
                ImageOps.exif_transpose(image, in_place=True)
            return Battlemat(LaunchImage(name, data, MEDIA_TYPES[fmt]), image, rotated)
    except Image.DecompressionBombError as exc:
        raise InvalidBattlemat(PIXEL_LIMIT) from exc
    except (OSError, SyntaxError) as exc:
        raise InvalidBattlemat("Not a readable image file.") from exc
