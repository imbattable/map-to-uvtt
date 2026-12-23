"""Square grid detection: periodicity of edge projections over sizes that tile the image exactly."""

import cv2
import numpy as np
from PIL import Image

MIN_SIZE = 50
MAX_RUNNERS_UP = 3


def tiles_exactly(size: int, width: int, height: int) -> bool:
    return size > 0 and width % size == 0 and height % size == 0


def _profile_scores(profile: np.ndarray, sizes: list[int]) -> dict[int, float]:
    trend = np.convolve(profile, np.ones(61) / 61, mode="same")
    p = profile - trend
    p = (p - p.mean()) / (p.std() + 1e-9)
    n = len(p)
    ac = np.correlate(p, p, "full")[n - 1 :] / n
    scores = {}
    for size in sizes:
        # AutoGrid's template idea: .scratch/detection-quality/research/autowall-review.md §5.7
        # Match all repeats against a unit-length template. Multiples miss peaks;
        # divisors spread their weight across unsupported repeats.
        repeats = ac[size::size]
        scores[size] = float(repeats.sum() / np.sqrt(len(repeats)))
    return scores


def _drawn_lines(profile: np.ndarray, step: int) -> bool:
    """Look for a one- or two-pixel stroke at the same phase in successive cells."""
    # A stroke must contrast with both flanks, not just mark a change of tile.
    # Center each window on an interior boundary; the border may not be drawn.
    start = step // 2
    stop = len(profile) - step + start
    middle = profile[start:stop]
    left, right = profile[start - 2 : stop - 2], profile[start + 2 : stop + 2]
    dark = middle + 16 <= np.minimum(left, right)
    light = middle - 16 >= np.maximum(left, right)
    return bool((dark | light).reshape(-1, step).all(axis=0).any())


def _alternating_edges(gray: np.ndarray, step: int) -> bool:
    """Check for alternating structural edges beneath fine texture on both axes."""
    height, width = gray.shape
    # An odd sample count keeps a central bin between successive boundaries.
    bins = 5
    shape = (width // step * bins, height // step * bins)
    coarse = cv2.resize(gray, shape, interpolation=cv2.INTER_AREA)
    coarse = cv2.GaussianBlur(coarse, (0, 0), 1)
    for axis in (0, 1):
        if _drawn_lines(gray.mean(axis=1 - axis), step):
            return False
        edges = np.abs(np.diff(coarse, axis=axis)).sum(axis=1 - axis)
        # Omit the outside margins, then fold interior edges over two steps.
        folded = edges[bins - 1 : -bins].reshape(-1, 2 * bins).mean(axis=0)
        # Compare shape, not strength: real grid lines can alternate in contrast.
        first, second = np.split(folded, 2)
        if (first - first.mean()) @ (second - second.mean()) >= 0:
            return False
    return True


def detect_grid(image: Image.Image) -> tuple[int | None, list[int]]:
    """Return the top grid size and up to three runner-up sizes (no confidence score)."""
    width, height = image.size
    sizes = [
        s for s in range(MIN_SIZE, min(width, height) // 2 + 1) if tiles_exactly(s, width, height)
    ]
    if not sizes:
        return None, []
    gray = np.asarray(image.convert("L"), dtype=np.float32)
    column_edges = np.abs(np.diff(gray, axis=1)).sum(axis=0)
    row_edges = np.abs(np.diff(gray, axis=0)).sum(axis=1)
    across = _profile_scores(column_edges, sizes)
    down = _profile_scores(row_edges, sizes)
    ranked = sorted(sizes, key=lambda s: (-min(across[s], down[s]), s))
    if len(ranked) > 1 and ranked[1] == 2 * ranked[0] and _alternating_edges(gray, ranked[0]):
        ranked[0], ranked[1] = ranked[1], ranked[0]
    return ranked[0], ranked[1 : 1 + MAX_RUNNERS_UP]
