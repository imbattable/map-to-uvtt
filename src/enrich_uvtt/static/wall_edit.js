// @ts-check

/** Pure geometry for editing walls. Coordinates are grid units. */

/** @typedef {{ points: [number, number][], source: string, doorwayEnds?: number[] }} Wall */

/** Carries the original ends of detector-joined walls through changes to point order.
 * @param {Wall} wall
 * @param {Set<[number, number]>} ends
 */
export function markDoorwayEnds(wall, ends) {
  const indices = wall.points.flatMap((p, i) => ends.has(p) ? [i] : []);
  if (indices.length) wall.doorwayEnds = indices;
  else delete wall.doorwayEnds;
  return wall;
}

/** @param {Wall} wall */
function doorwayEnds(wall) {
  return new Set(wall.doorwayEnds?.map((i) => wall.points[i]));
}

export const DRAWN = "gm-drawn";
export const EDITED = "gm-edited";

/** @param {number} value */
export function roundGrid(value) {
  return Math.round(value * 100) / 100;
}

/** How close two points, or a point and a line, must lie to count as the same place. */
export const ON_WALL = 0.02;

/**
 * Whether a wall is a ring: its first and last points coincide.
 * @param {Wall} wall
 */
export function isClosed(wall) {
  const first = wall.points[0];
  const last = wall.points[wall.points.length - 1];
  return wall.points.length > 2 && Math.hypot(first[0] - last[0], first[1] - last[1]) < ON_WALL;
}

/**
 * The point on segment a-b nearest to p, how far along it (0 to 1), and how far p is from it.
 * @param {number[]} p
 * @param {number[]} a
 * @param {number[]} b
 * @returns {{ point: [number, number], t: number, distance: number }}
 */
export function projectOnSegment(p, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const len2 = dx * dx + dy * dy;
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2));
  const point = /** @type {[number, number]} */ ([a[0] + t * dx, a[1] + t * dy]);
  return { point, t, distance: Math.hypot(p[0] - point[0], p[1] - point[1]) };
}

/**
 * Index of the point within `radius` grid units of (x, y), or -1.
 * @param {Wall} wall
 * @param {number} x
 * @param {number} y
 * @param {number} radius
 */
export function nearestPoint(wall, x, y, radius) {
  let best = -1;
  let bestDist = radius;
  wall.points.forEach(([px, py], i) => {
    const d = Math.hypot(px - x, py - y);
    if (d <= bestDist) {
      best = i;
      bestDist = d;
    }
  });
  return best;
}

/**
 * Moves one point; the shared first/last point of a closed wall moves together.
 * @param {Wall} wall
 * @param {number} index
 * @param {number} x
 * @param {number} y
 */
export function movePoint(wall, index, x, y) {
  const closed = isClosed(wall);
  const last = wall.points.length - 1;
  wall.points[index] = [x, y];
  if (closed && index === 0) wall.points[last] = [x, y];
  else if (closed && index === last) wall.points[0] = [x, y];
  wall.source = EDITED;
}

/**
 * Deletes one point, joining its neighbours; the shared first/last point of a closed wall
 * goes as one. Returns false when fewer than two points are left, so the wall should go.
 * @param {Wall} wall
 * @param {number} index
 */
export function deletePoint(wall, index) {
  const ends = doorwayEnds(wall);
  const last = wall.points.length - 1;
  const closed = isClosed(wall);
  if (closed && (index === 0 || index === last)) {
    const ring = wall.points.slice(1, last);
    wall.points = ring.length > 2 ? [...ring, ring[0]] : ring;
  } else {
    wall.points.splice(index, 1);
    // Two distinct points cannot enclose anything, so the ring opens into a line.
    if (closed && wall.points.length < 4) wall.points.pop();
  }
  wall.source = EDITED;
  markDoorwayEnds(wall, ends);
  return dedupe(wall.points).length > 1;
}

/**
 * Splits a wall at the point on it nearest to (x, y).
 * Returns null when the split would leave a piece without length.
 * @param {Wall} wall
 * @param {number} x
 * @param {number} y
 * @returns {Wall[] | null}
 */
export function splitWall(wall, x, y) {
  const ends = doorwayEnds(wall);
  let best = { dist: Infinity, segment: 0, point: /** @type {[number, number]} */ ([0, 0]) };
  for (let i = 1; i < wall.points.length; i++) {
    const [ax, ay] = wall.points[i - 1];
    const [bx, by] = wall.points[i];
    const found = projectOnSegment([x, y], [ax, ay], [bx, by]);
    const point = /** @type {[number, number]} */ ([roundGrid(found.point[0]), roundGrid(found.point[1])]);
    const dist = Math.hypot(x - point[0], y - point[1]);
    if (dist < best.dist) best = { dist, segment: i, point };
  }
  const { segment, point } = best;
  const before = wall.points.slice(0, segment);
  const after = wall.points.slice(segment);
  const same = (/** @type {[number, number]} */ p) => p[0] === point[0] && p[1] === point[1];
  const head = same(before[before.length - 1]) ? before : [...before, point];
  const tail = same(after[0]) ? after : [point, ...after];

  if (isClosed(wall)) {
    // A ring has no ends, so splitting it re-opens it at the split point.
    const opened = dedupe([...tail, ...wall.points.slice(1, segment), point]);
    return opened.length > 1 ? [markDoorwayEnds({ points: opened, source: EDITED }, ends)] : null;
  }
  if (head.length < 2 || tail.length < 2) return null;
  return [
    markDoorwayEnds({ points: head, source: EDITED }, ends),
    markDoorwayEnds({ points: tail, source: EDITED }, ends),
  ];
}

/**
 * Drops consecutive duplicate points.
 * @param {[number, number][]} points
 */
export function dedupe(points) {
  return points.filter((p, i) => i === 0 || p[0] !== points[i - 1][0] || p[1] !== points[i - 1][1]);
}
