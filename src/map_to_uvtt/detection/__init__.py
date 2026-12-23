"""Battlemat detection: grid, walls, object outlines, portals, and lights."""

from map_to_uvtt.detection.common import WallStrategy
from map_to_uvtt.detection.draft import WallDraft, detect_draft
from map_to_uvtt.detection.grid import detect_grid
from map_to_uvtt.detection.light_detect import detect_lights

__all__ = ["WallDraft", "WallStrategy", "detect_draft", "detect_grid", "detect_lights"]
