"""Battlemat detection: grid, walls, object outlines, portals, and lights."""

from enrich_uvtt.detection.common import WallStrategy
from enrich_uvtt.detection.draft import WallDraft, detect_draft
from enrich_uvtt.detection.grid import detect_grid
from enrich_uvtt.detection.light_detect import detect_lights

__all__ = ["WallDraft", "WallStrategy", "detect_draft", "detect_grid", "detect_lights"]
