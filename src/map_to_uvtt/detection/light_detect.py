"""Light detection: small bright warm blobs (flames). Ported from the detection bake-off.

All coordinates are in grid units; light range is always in grid squares.
"""

import math

import cv2
import numpy as np

from map_to_uvtt.detection.common import resize_to_ppg

DEFAULT_RANGE = 8
DEFAULT_INTENSITY = 1
DEFAULT_COLOR = "ffffb450"
DEFAULT_SHADOWS = True


def new_light(x: float, y: float) -> dict:
    """A light with the standard-torch defaults, whether detected or hand-placed."""
    return {
        "position": [x, y],
        "range": DEFAULT_RANGE,
        "intensity": DEFAULT_INTENSITY,
        "color": DEFAULT_COLOR,
        "shadows": DEFAULT_SHADOWS,
    }


def detect_lights(rgb: np.ndarray, ppg: float) -> list[dict]:
    """Bright, saturated, warm blobs up to ~half a cell across; nearby blobs merge into one."""
    img, g = resize_to_ppg(rgb, ppg)
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    flame = ((h <= 35) & (s >= 110) & (v >= 215)) | ((v >= 250) & (s >= 50) & (h <= 40))
    mask = flame.astype(np.uint8)
    n, component_ids, stats, centroids = cv2.connectedComponentsWithStats(mask)
    # Fill small white-hot gaps for neighbourhood support only. White pixels
    # cannot seed lights, join components or move their centres.
    kernel = np.ones((3, 3), np.uint8)
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    white = (v >= 245) & (s < 50)
    support = np.where(white, closed, mask)
    # Thin gilded strokes lack a warm interior. Strongly saturated flames
    # can still read clearly at smaller sizes.
    inner = cv2.erode(support, kernel)
    core = cv2.erode(inner, kernel)
    # A pale highlight can share the saturated interior of the same flame.
    saturated = cv2.dilate(inner * (s >= 200), kernel)
    hot = (v >= 245) & ((core > 0) | ((inner > 0) & (saturated > 0)))
    highlights = np.bincount(component_ids[hot].astype(np.intp), minlength=n)
    points = [
        centroids[i] / g
        for i in range(1, n)
        if highlights[i] >= 3
        and stats[i, cv2.CC_STAT_AREA] <= 0.3 * g * g
        and max(stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]) <= 0.7 * g
    ]
    merged: list[list[np.ndarray]] = []
    for p in points:
        for group in merged:
            if math.dist(p, np.mean(group, axis=0)) < 0.6:
                group.append(p)
                break
        else:
            merged.append([p])
    centres = (np.mean(group, axis=0) for group in merged)
    return [new_light(round(float(x), 2), round(float(y), 2)) for x, y in centres]
