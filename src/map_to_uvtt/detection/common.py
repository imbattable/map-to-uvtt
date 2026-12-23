"""Shared internal types and helpers for battlemat detection modules."""

import math
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np

from map_to_uvtt.geometry import Point as Point
from map_to_uvtt.geometry import Polyline as Polyline
from map_to_uvtt.geometry import Segment as Segment

ROUND = 6
MAX_WORK_PPG = 40
Crossing = Callable[[Segment], bool]
WallStrategy = Literal["floor-boundary", "paired-edges"]


@dataclass(frozen=True)
class WallBand:
    centreline: Segment
    thickness: float


def rounded_point(x: float, y: float) -> Point:
    return (round(x, ROUND), round(y, ROUND))


def closest_point(p: Point, seg: Segment) -> Point:
    (ax, ay), (bx, by) = seg
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / length2))
    return (ax + t * dx, ay + t * dy)


def dist_to_segment(p: Point, seg: Segment) -> float:
    return math.dist(p, closest_point(p, seg))


def resize_to_ppg(
    rgb: np.ndarray, ppg: float, target: int = MAX_WORK_PPG
) -> tuple[np.ndarray, int]:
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
