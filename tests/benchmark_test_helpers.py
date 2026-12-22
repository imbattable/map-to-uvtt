"""Shared synthetic report factories for benchmark probe tests."""

from scripts.benchmark.probes import PROBE_VERSION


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
