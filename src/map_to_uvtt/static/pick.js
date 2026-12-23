// @ts-check

import { isClosed, projectOnSegment } from "./wall_edit.js";

/** @typedef {import("./wall_edit.js").Wall} Wall */
/** @typedef {import("./portals.js").Portal} Portal */
/** @typedef {import("./lights.js").Light} Light */
/** @typedef {"structural" | "outlines"} WallLayer */
/**
 * The one selected feature. `point` and `end` are -1 when the feature itself is selected.
 * @typedef {{ kind: "wall", layer: WallLayer, wall: Wall, point: number }
 *   | { kind: "portal", portal: Portal, end: number }
 *   | { kind: "light", light: Light }} Selection
 */
/**
 * What is drawn; lights are the only layer the GM can hide while editing.
 * @typedef {{ structural: boolean, outlines: boolean, portals: boolean, lights: boolean }} Visible
 */
/** @typedef {{ structural: Wall[], outlines: Wall[], portals: Portal[], lights: Light[] }} Features */

/** Screen-space pick radius in pixels. */
export const PICK_PX = 10;
const LIGHT_PICK_PX = 12;

/**
 * Distance from (px, py) to the segment a-b, in the units of the arguments.
 * @param {number} px
 * @param {number} py
 * @param {number[]} a
 * @param {number[]} b
 */
export function segmentDistance(px, py, a, b) {
  return projectOnSegment([px, py], a, b).distance;
}

/**
 * @param {Wall} wall
 * @param {number} px
 * @param {number} py
 */
export function distanceToWall(px, py, wall) {
  let best = Infinity;
  for (let i = 1; i < wall.points.length; i++) {
    best = Math.min(best, segmentDistance(px, py, wall.points[i - 1], wall.points[i]));
  }
  return best;
}

/**
 * Everything within the pick radius of an image-pixel position, best first: points and portal
 * ends, then portals, structural lines, object outlines, and lights; nearer first within a tier.
 * @param {Features} features
 * @param {Visible} visible
 * @param {number} px image-pixel x
 * @param {number} py image-pixel y
 * @param {number} pixelsPerGrid
 * @param {number} scale
 * @returns {Selection[]}
 */
export function candidatesAt(features, visible, px, py, pixelsPerGrid, scale) {
  const radius = PICK_PX / scale;
  /** @type {{ tier: number, distance: number, target: Selection }[]} */
  const found = [];
  /** @param {number[]} point */
  const toImage = (point) => [point[0] * pixelsPerGrid, point[1] * pixelsPerGrid];
  /**
   * @param {WallLayer} layer
   * @param {Wall[]} walls
   * @param {number} lineTier
   */
  const addWalls = (layer, walls, lineTier) => {
    for (const wall of walls) {
      const skip = isClosed(wall) ? wall.points.length - 1 : -1;
      wall.points.forEach((point, index) => {
        const [x, y] = toImage(point);
        const distance = Math.hypot(px - x, py - y);
        if (index !== skip && distance <= radius) {
          found.push({ tier: 0, distance, target: { kind: "wall", layer, wall, point: index } });
        }
      });
      const distance = Math.min(
        ...wall.points.slice(1).map((p, i) => segmentDistance(px, py, toImage(wall.points[i]), toImage(p))),
      );
      if (distance <= radius) {
        found.push({ tier: lineTier, distance, target: { kind: "wall", layer, wall, point: -1 } });
      }
    }
  };
  if (visible.portals) {
    for (const portal of features.portals) {
      const [a, b] = portal.bounds.map(toImage);
      [a, b].forEach((end, index) => {
        const distance = Math.hypot(px - end[0], py - end[1]);
        if (distance <= radius) found.push({ tier: 0, distance, target: { kind: "portal", portal, end: index } });
      });
      const distance = segmentDistance(px, py, a, b);
      if (distance <= radius) found.push({ tier: 1, distance, target: { kind: "portal", portal, end: -1 } });
    }
  }
  if (visible.structural) addWalls("structural", features.structural, 2);
  if (visible.outlines) addWalls("outlines", features.outlines, 3);
  if (visible.lights) {
    for (const light of features.lights) {
      const [x, y] = toImage(light.position);
      const distance = Math.hypot(px - x, py - y);
      if (distance <= LIGHT_PICK_PX / scale) found.push({ tier: 4, distance, target: { kind: "light", light } });
    }
  }
  found.sort((p, q) => p.tier - q.tier || p.distance - q.distance);
  return found.map((f) => f.target);
}

/**
 * Whether two selections are the same target. With `anyPoint`, a different point or end of the
 * same feature still counts.
 * @param {Selection | null} a
 * @param {Selection | null} b
 * @param {boolean} [anyPoint]
 */
export function sameTarget(a, b, anyPoint = false) {
  if (!a || !b || a.kind !== b.kind) return false;
  if (a.kind === "wall" && b.kind === "wall") return a.wall === b.wall && (anyPoint || a.point === b.point);
  if (a.kind === "portal" && b.kind === "portal") return a.portal === b.portal && (anyPoint || a.end === b.end);
  return a.kind === "light" && b.kind === "light" && a.light === b.light;
}
