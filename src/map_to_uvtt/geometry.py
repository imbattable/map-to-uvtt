"""Grid geometry shared by detection and export."""

Point = tuple[float, float]
Segment = tuple[Point, Point]
Polyline = list[Point]


def clip_interval(a: Point, b: Point, w: float, h: float) -> tuple[float, float] | None:
    """Liang-Barsky interval of segment a-b inside [0, w] x [0, h]."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, a[0]), (dx, w - a[0]), (-dy, a[1]), (dy, h - a[1])):
        if p == 0:
            if q < 0:
                return None
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return t0, t1
