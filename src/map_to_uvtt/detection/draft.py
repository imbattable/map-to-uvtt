"""Wall and portal detection shared by the editor and the benchmark."""

from dataclasses import dataclass

import numpy as np

from map_to_uvtt.detection.common import Polyline, WallBand, WallStrategy
from map_to_uvtt.detection.curved_walls import detect_curved_walls
from map_to_uvtt.detection.painted_portals import fit_jambs, painted_portals
from map_to_uvtt.detection.portals import Portal, place_portals
from map_to_uvtt.detection.wall_cleanup import clean_walls
from map_to_uvtt.detection.wall_detect import (
    detect_walls,
    framed_walls,
    pick_strategy,
    pixel_floor_walls,
)


@dataclass
class WallDraft:
    structural_walls: list[Polyline]
    editor_walls: list[Polyline]
    object_outlines: list[Polyline]
    portals: list[Portal]
    auto_strategy: WallStrategy
    strategy_used: WallStrategy


def detect_draft(rgb: np.ndarray, ppg: float, strategy: WallStrategy | None = None) -> WallDraft:
    height, width = rgb.shape[:2]
    auto = pick_strategy(rgb, ppg)
    used = strategy or auto
    extra_portals = None
    require_wood_gap = False
    pixel = pixel_floor_walls(rgb, ppg) if used == "floor-boundary" else None
    if pixel is not None:
        structural, outlines = clean_walls(pixel.segments, width / ppg, height / ppg, pixel.blocked)
    else:
        segments, blocked = detect_walls(rgb, ppg, used, auto=auto)
        framed = None
        if used == "paired-edges":
            bands = [s for s in segments if isinstance(s, WallBand)]
            curved = detect_curved_walls(rgb, ppg, bands)
            if curved is None:
                framed = framed_walls(rgb, ppg, bands)
        else:
            curved = None
        if curved is not None:
            structural, outlines = curved.structural_walls, curved.object_outlines
            extra_portals = curved.gap_portals
        elif framed is not None:
            structural, extra_portals = framed
            outlines = []
            require_wood_gap = True
        else:
            structural, outlines = clean_walls(segments, width / ppg, height / ppg, blocked)
            if used == "paired-edges":
                painted = painted_portals(rgb, ppg, structural)
                # Repeated framed portals establish a stronger convention than
                # isolated brown bars or gaps between furniture outlines.
                if len(painted) >= 2:
                    structural, extra_portals = fit_jambs(structural, painted)
                    require_wood_gap = True
    # A real doorway between wall ends and a cut through a wall look alike after detection.
    open_ends = {p for wall in structural if wall[0] != wall[-1] for p in (wall[0], wall[-1])}
    placed = place_portals(
        rgb,
        ppg,
        structural,
        extra_candidates=extra_portals,
        require_wood_gap=require_wood_gap,
        pixel=pixel,
        void_connectors=used == auto == "floor-boundary" and pixel is None,
    )
    for portal in placed.portals:
        portal["wall_ends"] = [end in open_ends for end in portal["bounds"]]
    return WallDraft(placed.drawn_walls, placed.editor_walls, outlines, placed.portals, auto, used)
