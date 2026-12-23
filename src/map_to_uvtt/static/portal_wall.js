// @ts-check

import { distanceToWall } from "./pick.js";
import { isClosed, markDoorwayEnds, ON_WALL, projectOnSegment, roundGrid } from "./wall_edit.js";

/**
 * Pure geometry for portals on structural walls. Coordinates are grid units.
 * Walls are stored whole; the gap a portal cuts is derived from where its ends lie.
 */

/** @typedef {import("./wall_edit.js").Wall} Wall */
/** @typedef {import("./portals.js").Portal} Portal */
/** @typedef {[number, number]} Point */

export { ON_WALL };
/** Pieces shorter than this are not worth keeping. */
const MIN_PIECE = 0.005;

/** @param {Point[]} points */
function pathLength(points) {
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    total += Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]);
  }
  return total;
}

/**
 * The point on a wall nearest to (x, y), with how far along the wall it is.
 * @param {Wall} wall
 * @param {number} x
 * @param {number} y
 * @returns {{ point: Point, s: number, distance: number }}
 */
export function locate(wall, x, y) {
  let best = { point: /** @type {Point} */ ([x, y]), s: 0, distance: Infinity };
  let before = 0;
  for (let i = 1; i < wall.points.length; i++) {
    const a = wall.points[i - 1];
    const b = wall.points[i];
    const found = projectOnSegment([x, y], a, b);
    const point = /** @type {Point} */ ([roundGrid(found.point[0]), roundGrid(found.point[1])]);
    const distance = Math.hypot(x - point[0], y - point[1]);
    if (distance < best.distance) best = { point, s: before + found.t * Math.hypot(b[0] - a[0], b[1] - a[1]), distance };
    before += Math.hypot(b[0] - a[0], b[1] - a[1]);
  }
  return best;
}

/**
 * The wall nearest to (x, y) within `radius`, with the point on it.
 * @param {Wall[]} walls
 * @param {number} x
 * @param {number} y
 * @param {number} radius
 */
export function nearestWall(walls, x, y, radius) {
  /** @type {{ wall: Wall, point: Point, s: number, distance: number } | null} */
  let best = null;
  for (const wall of walls) {
    const found = locate(wall, x, y);
    if (found.distance <= radius && (!best || found.distance < best.distance)) {
      best = { wall, ...found };
    }
  }
  return best;
}

/**
 * The stretches of a wall a portal cuts, as [from, to] distances along it, or null when the
 * portal does not sit on the wall. A portal sits on a wall when both ends lie on it and the wall
 * runs between them in a straight line: across a corner, or across the open ends of a wall, it
 * is a separate feature and cuts nothing. A ring is cut the shorter way round.
 * @param {Portal} portal
 * @param {Wall} wall
 * @returns {[number, number][] | null}
 */
function cutBy(portal, wall) {
  if (!portal.bounds.every(([x, y]) => distanceToWall(x, y, wall) < ON_WALL)) return null;
  const length = pathLength(wall.points);
  const [a, b] = portal.bounds.map(([x, y]) => locate(wall, x, y).s);
  const lo = Math.min(a, b);
  const hi = Math.max(a, b);
  const closed = isClosed(wall);
  const chord = Math.hypot(portal.bounds[1][0] - portal.bounds[0][0], portal.bounds[1][1] - portal.bounds[0][1]);
  const along = closed ? Math.min(hi - lo, length - (hi - lo)) : hi - lo;
  if (along > chord * 1.05 + ON_WALL) return null;
  if (!closed && lo < ON_WALL && hi > length - ON_WALL) return null;
  return closed && hi - lo > length / 2 ? [[0, lo], [hi, length]] : [[lo, hi]];
}

/**
 * The structural wall a portal sits on, or null when it is freestanding.
 * @param {Portal} portal
 * @param {Wall[]} structural
 */
export function hostOf(portal, structural) {
  return structural.find((wall) => cutBy(portal, wall) !== null) ?? null;
}

/**
 * Where a portal end goes when the pointer is at (x, y). An end on a wall slides along it; a
 * freestanding portal's end re-attaches when dragged back onto the wall the other end is on.
 * Alt lets go of the wall.
 * @param {Portal} portal
 * @param {number} end
 * @param {Wall[]} structural
 * @param {number} x
 * @param {number} y
 * @param {number} radius grid units
 * @param {boolean} alt
 * @returns {Point}
 */
export function endPoint(portal, end, structural, x, y, radius, alt) {
  if (alt) return [roundGrid(x), roundGrid(y)];
  const host = hostOf(portal, structural);
  if (host) return locate(host, x, y).point;
  const [ox, oy] = portal.bounds[1 - end];
  const other = structural.find((wall) => distanceToWall(ox, oy, wall) < ON_WALL);
  if (other && distanceToWall(x, y, other) <= radius) return locate(other, x, y).point;
  return [roundGrid(x), roundGrid(y)];
}

/**
 * The part of a polyline between two distances along it.
 * @param {Point[]} points
 * @param {number} from
 * @param {number} to
 * @returns {Point[]}
 */
function subPath(points, from, to) {
  /** @type {Point[]} */
  const out = [];
  /** @param {Point} p */
  const push = (p) => {
    const last = out[out.length - 1];
    if (!last || last[0] !== p[0] || last[1] !== p[1]) out.push(p);
  };
  let before = 0;
  for (let i = 1; i < points.length; i++) {
    const [ax, ay] = points[i - 1];
    const [bx, by] = points[i];
    const len = Math.hypot(bx - ax, by - ay);
    const after = before + len;
    /** @param {number} s @returns {Point} */
    const at = (s) => {
      // Keep detector vertices exact. Rounding only the wall leaves a sight gap at the jamb.
      if (Math.abs(s - before) < 1e-9) return [ax, ay];
      if (Math.abs(s - after) < 1e-9) return [bx, by];
      const t = len === 0 ? 0 : (s - before) / len;
      return [roundGrid(ax + (bx - ax) * t), roundGrid(ay + (by - ay) * t)];
    };
    if (after > from && before < to) {
      if (before <= from) push(at(from));
      else push([ax, ay]);
      if (after >= to) push(at(to));
    }
    before = after;
  }
  return out;
}

/**
 * Sorts stretches and joins the ones that touch.
 * @param {[number, number][]} stretches
 */
function mergeStretches(stretches) {
  stretches.sort((p, q) => p[0] - q[0]);
  /** @type {[number, number][]} */
  const merged = [];
  for (const stretch of stretches) {
    const last = merged[merged.length - 1];
    if (last && stretch[0] <= last[1]) last[1] = Math.max(last[1], stretch[1]);
    else merged.push([...stretch]);
  }
  return merged;
}

/**
 * The wall as drawn and exported: whole minus the gaps its portals cut.
 * @param {Wall} wall
 * @param {Portal[]} portals every portal; those not hosted on this wall are ignored
 * @param {Wall[]} structural every structural wall, to decide which wall hosts a portal
 * @returns {Wall[]}
 */
export function cutWall(wall, portals, structural) {
  const length = pathLength(wall.points);
  const closed = isClosed(wall);
  const removed = mergeStretches(
    portals.flatMap((portal) => (hostOf(portal, structural) === wall ? (cutBy(portal, wall) ?? []) : [])),
  );
  if (removed.length === 0) return [wall];
  /** @type {[number, number][]} */
  const kept = [];
  let at = 0;
  for (const [from, to] of removed) {
    if (from - at > MIN_PIECE) kept.push([at, from]);
    at = Math.max(at, to);
  }
  if (length - at > MIN_PIECE) kept.push([at, length]);
  const pieces = kept.map(([from, to]) => subPath(wall.points, from, to));
  if (closed && kept.length > 1 && kept[0][0] === 0 && kept[kept.length - 1][1] === length) {
    // the ring's start lies inside a kept stretch, so the first and last pieces are one
    const last = /** @type {Point[]} */ (pieces.pop());
    pieces[0] = [...last, ...pieces[0].slice(1)];
  }
  return pieces.filter((points) => points.length > 1).map((points) => ({ points, source: wall.source }));
}

/**
 * Every structural wall as drawn and exported.
 * @param {Wall[]} structural
 * @param {Portal[]} portals
 */
export function cutWalls(structural, portals) {
  return structural.flatMap((wall) => cutWall(wall, portals, structural));
}

/** @param {number[]} p @param {number[]} q */
function sameAs(p, q) {
  return Math.hypot(p[0] - q[0], p[1] - q[1]) < ON_WALL;
}

/**
 * Which ends of an open wall (0 = first point, 1 = last) lie at a point.
 * @param {Wall} wall
 * @param {number[]} point
 */
function endsAt(wall, point) {
  const last = wall.points.length - 1;
  if (isClosed(wall)) return [];
  return [0, last].flatMap((index, end) => (sameAs(wall.points[index], point) ? [end] : []));
}

/**
 * The open wall end points that move with a portal end at this point.
 * @param {Wall[]} walls
 * @param {Point} point
 */
export function gluedEndsAt(walls, point) {
  return walls.flatMap((wall) => {
    const indices = new Set(endsAt(wall, point).map((end) => end === 0 ? 0 : wall.points.length - 1));
    for (const i of wall.doorwayEnds ?? []) {
      if (sameAs(wall.points[i], point)) indices.add(i);
    }
    return [...indices].map((index) => ({ wall, index }));
  });
}

/** Joined ends become ordinary points again once their portal has left and the gap heals.
 * @param {Wall[]} walls
 * @param {Portal[]} portals
 */
export function releaseHealedEnds(walls, portals) {
  for (const wall of walls) {
    if (!wall.doorwayEnds) continue;
    wall.doorwayEnds = wall.doorwayEnds.filter((i) =>
      portals.some((portal) => portal.bounds.some((p) => sameAs(p, wall.points[i])))
    );
    if (!wall.doorwayEnds.length) delete wall.doorwayEnds;
  }
}

/**
 * Detection cuts walls at portals; this puts the pieces a detected portal separates back into whole
 * walls, so the cut is derived from the portal's ends from then on. A portal the GM made or moved
 * never joins walls: its ends say nothing about how detection cut them.
 * @param {Wall[]} walls
 * @param {Portal[]} portals
 * @returns {Wall[]}
 */
export function joinAtPortals(walls, portals) {
  let list = [...walls];
  /** @type {Set<Point>} */
  const doorwayEnds = new Set();
  for (const portal of portals) {
    if (portal.source !== "detector" || hostOf(portal, list)) continue;
    const [a, b] = portal.bounds;
    const selfIndex = list.findIndex((wall) =>
      endsAt(wall, a).some((end) => endsAt(wall, b).includes(1 - end))
    );
    if (selfIndex >= 0) {
      const selfWall = list[selfIndex];
      // Only a cut closed ring closes back onto itself; a freestanding portal across an open
      // wall's two ends (or a 2-point line) must not close or join an adjacent wall.
      const closeRing = portal.freestanding !== undefined
        ? !portal.freestanding
        : !(portal.wall_ends?.[0] === true && portal.wall_ends?.[1] === true);
      if (selfWall.points.length > 2 && closeRing) {
        [selfWall, selfWall].forEach((wall, i) => {
          if (portal.wall_ends?.[i] === false) return;
          for (const end of endsAt(wall, portal.bounds[i])) {
            doorwayEnds.add(wall.points[end === 0 ? 0 : wall.points.length - 1]);
          }
        });
        list[selfIndex] = { ...selfWall, points: [...selfWall.points, selfWall.points[0]] };
      }
      continue;
    }
    const ia = list.findIndex((wall) => endsAt(wall, a).length > 0);
    if (ia < 0) continue;
    const first = list[ia];
    const ib = list.findIndex((wall, i) => i !== ia && endsAt(wall, b).length > 0);
    if (ib < 0) continue;
    const second = list[ib];
    // Remember genuine wall ends, not the two artificial ends of a cut through a wall's middle.
    [first, second].forEach((wall, i) => {
      if (portal.wall_ends?.[i] === false) return;
      for (const end of endsAt(wall, portal.bounds[i])) doorwayEnds.add(wall.points[end === 0 ? 0 : wall.points.length - 1]);
    });
    const head = endsAt(first, a).includes(1) ? first.points : [...first.points].reverse();
    const tail = endsAt(second, b).includes(0) ? second.points : [...second.points].reverse();
    const joined = { ...first, points: [...head, ...tail] };
    list = list.flatMap((wall, i) => (i === ia ? [joined] : i === ib ? [] : [wall]));
  }
  return list.map((wall) => markDoorwayEnds(wall, doorwayEnds));
}
