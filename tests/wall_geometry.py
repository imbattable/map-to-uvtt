"""Shared wall-geometry helpers for detector tests."""


def ray_hits_walls(
    walls: list[list[tuple[float, float]]],
    start: tuple[float, float],
    end: tuple[float, float],
) -> bool:
    def orient(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def on_seg(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> bool:
        return (
            min(p[0], r[0]) - 1e-9 <= q[0] <= max(p[0], r[0]) + 1e-9
            and min(p[1], r[1]) - 1e-9 <= q[1] <= max(p[1], r[1]) + 1e-9
        )

    def hits(c: tuple[float, float], d: tuple[float, float]) -> bool:
        o1, o2 = orient(start, end, c), orient(start, end, d)
        o3, o4 = orient(c, d, start), orient(c, d, end)
        if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0):
            return True
        return (
            (abs(o1) <= 1e-9 and on_seg(start, c, end))
            or (abs(o2) <= 1e-9 and on_seg(start, d, end))
            or (abs(o3) <= 1e-9 and on_seg(c, start, d))
            or (abs(o4) <= 1e-9 and on_seg(c, end, d))
        )

    return any(hits(a, b) for wall in walls for a, b in zip(wall, wall[1:], strict=False))


def node_degrees(walls: list[list[tuple[float, float]]]) -> dict[tuple[float, float], int]:
    deg: dict[tuple[float, float], int] = {}
    for wall in walls:
        for a, b in zip(wall, wall[1:], strict=False):
            deg[a] = deg.get(a, 0) + 1
            deg[b] = deg.get(b, 0) + 1
    return deg
