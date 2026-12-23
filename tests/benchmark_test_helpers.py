"""Shared synthetic cases and reports for benchmark probe tests."""

import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.benchmark.probes import PROBE_VERSION
from scripts.benchmark.runner import CASES


def setup_room_case(root: Path):
    ppg = 40
    pixels = np.full((10 * ppg, 10 * ppg, 3), 20, np.uint8)
    pixels[2 * ppg : 8 * ppg, 2 * ppg : 8 * ppg] = (190, 180, 160)
    # Free-standing pillar (object outline, must NOT block enclosure probes).
    pixels[4 * ppg : int(5.6 * ppg), 4 * ppg : int(5.6 * ppg)] = 20
    pixels[76:85, 160:201] = (150, 90, 40)  # door at (4..5, 2)

    case = CASES[4]  # 05-bone-crypt
    (root / case.image).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels).save(root / case.image)
    square = [(2.0, 2.0), (8.0, 2.0), (8.0, 8.0), (2.0, 8.0), (2.0, 2.0)]
    key = {
        "resolution": {"map_size": {"x": 10, "y": 10}, "pixels_per_grid": 50},
        "line_of_sight": [[{"x": x, "y": y} for x, y in square]],
        "objects_line_of_sight": [
            [
                {"x": 4, "y": 4},
                {"x": 5.6, "y": 4},
                {"x": 5.6, "y": 5.6},
                {"x": 4, "y": 5.6},
                {"x": 4, "y": 4},
            ]
        ],
        "portals": [{"bounds": [{"x": 4, "y": 2}, {"x": 5, "y": 2}], "closed": True}],
        "lights": [],
    }
    (root / case.key).write_text(json.dumps(key), encoding="utf8")
    return case


def make_probe_report(probes_by_strategy: dict[str, list[dict]]) -> dict:
    """Build a minimal valid benchmark report with identical strategy scores and custom probes."""
    wall_score = {
        "precision": 1.0,
        "recall": 1.0,
        "f1": 1.0,
        "draft_count": 1,
        "draft_length": 24.0,
        "key_length": 24.0,
    }
    portal_score = {"scored": True, "tp": 1, "fp": 0, "fn": 0}
    strategies = {
        name: {
            "walls": dict(wall_score),
            "structural_walls": dict(wall_score),
            "object_outlines": dict(wall_score),
            "portals": dict(portal_score),
            "max_dent": 0.0,
            "near_misses": 0,
            "probes": list(probes_by_strategy.get(name, [])),
        }
        for name in ("floor-boundary", "paired-edges")
    }
    return {
        "version": 1,
        "revision": "rev-a",
        "scope": "focused",
        "selectors": ["05"],
        "case_ids": ["05-bone-crypt"],
        "tolerances": {"wall": 0.3, "portal": 0.75, "light": 1.0},
        "probe_version": PROBE_VERSION,
        "cases": [
            {
                "id": "05-bone-crypt",
                "group": "core",
                "fingerprints": {"input_sha256": "a" * 64, "key_sha256": "b" * 64},
                "confirmed_grid": {
                    "pixels_per_grid": 40.0,
                    "map_size": {"x": 10, "y": 10},
                    "image_size": {"width": 400, "height": 400},
                },
                "auto_strategy": "floor-boundary",
                "grid": {"top": 40, "runners_up": [], "answer_key": 40.0, "key_offered": True},
                "lights": {"scored": False, "fp": 0},
                "strategies": strategies,
            }
        ],
    }
