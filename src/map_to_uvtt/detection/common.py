"""Shared internal types and helpers for battlemat detection modules."""

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np

Point = tuple[float, float]
Segment = tuple[Point, Point]
Polyline = list[Point]
Crossing = Callable[[Segment], bool]
WallStrategy = Literal["floor-boundary", "paired-edges"]


@dataclass(frozen=True)
class WallBand:
    centreline: Segment
    thickness: float


def resize_to_ppg(rgb: np.ndarray, ppg: float, target: int) -> tuple[np.ndarray, int]:
    """Scale an RGB battlemat image to a target pixels-per-grid resolution."""
    scale = target / ppg
    return cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA), target


def connected_components[T: Sequence[Point]](lines: list[T]) -> list[list[T]]:
    """Group polylines or segments that share at least one point."""
    parent: dict[Point, Point] = {}

    def find(p: Point) -> Point:
        parent.setdefault(p, p)
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    for line in lines:
        for p in line[1:]:
            parent[find(p)] = find(line[0])
    groups: dict[Point, list[T]] = defaultdict(list)
    for line in lines:
        groups[find(line[0])].append(line)
    return list(groups.values())
