// @ts-check

import { isClosed, projectOnSegment, roundGrid } from "./wall_edit.js";

/** @typedef {import("./wall_edit.js").Wall} Wall */
/** @typedef {import("./pick.js").Features} Features */
/** @typedef {import("./pick.js").Visible} Visible */
/**
 * Where a new or dragged point lands: on an existing point (ring) or on a section (square).
 * `position` is in grid units.
 * @typedef {{ kind: "point" | "section", position: [number, number] }} SnapTarget
 */

/** Screen-space snap radius in pixels. */
export const SNAP_PX = 8;

/**
 * The point or section a position snaps to, or null. Wall, outline, and portal-end points win
 * over sections; nearer wins within each kind. No snap-to-grid.
 * @param {Features} features
 * @param {Visible} visible
 * @param {number} px image-pixel x
 * @param {number} py image-pixel y
 * @param {number} pixelsPerGrid
 * @param {number} scale
 * @param {{ skipWall?: Wall, skipPortal?: object, movingPoints?: ReadonlySet<number[]>, extraPoints?: [number, number][] }} [options]
 *   `skipWall`/`skipPortal` is what is being dragged, which must not snap onto itself;
 *   points moving with it and their incident sections are not stationary targets either;
 *   `extraPoints` are grid-unit points of a wall still being drawn.
 * @returns {SnapTarget | null}
 */
export function snapTarget(features, visible, px, py, pixelsPerGrid, scale, options = {}) {
  const radius = SNAP_PX / scale;
  /** @type {{ distance: number, position: [number, number] }[]} */
  const points = [];
  /** @type {{ distance: number, position: [number, number] }[]} */
  const sections = [];
  /** @param {number[]} point */
  const offerPoint = (point) => {
    if (options.movingPoints?.has(point)) return;
    const distance = Math.hypot(px - point[0] * pixelsPerGrid, py - point[1] * pixelsPerGrid);
    if (distance <= radius && (!points.length || distance < points[0].distance)) {
      points[0] = { distance, position: [point[0], point[1]] };
    }
  };
  /**
   * @param {number[]} a
   * @param {number[]} b
   */
  const offerSection = (a, b) => {
    if (options.movingPoints?.has(a) || options.movingPoints?.has(b)) return;
    const [ax, ay] = [a[0] * pixelsPerGrid, a[1] * pixelsPerGrid];
    const [bx, by] = [b[0] * pixelsPerGrid, b[1] * pixelsPerGrid];
    const { point, distance } = projectOnSegment([px, py], [ax, ay], [bx, by]);
    if (distance > radius || (sections.length && distance >= sections[0].distance)) return;
    sections[0] = {
      distance,
      position: [roundGrid(point[0] / pixelsPerGrid), roundGrid(point[1] / pixelsPerGrid)],
    };
  };
  /** @param {Wall[]} walls */
  const offerWalls = (walls) => {
    for (const wall of walls) {
      if (wall === options.skipWall) continue;
      const count = isClosed(wall) ? wall.points.length - 1 : wall.points.length;
      for (let i = 0; i < count; i++) offerPoint(wall.points[i]);
      for (let i = 1; i < wall.points.length; i++) offerSection(wall.points[i - 1], wall.points[i]);
    }
  };
  if (visible.structural) offerWalls(features.structural);
  if (visible.outlines) offerWalls(features.outlines);
  if (visible.portals) {
    for (const portal of features.portals) {
      if (portal !== options.skipPortal) portal.bounds.forEach(offerPoint);
    }
  }
  for (const point of options.extraPoints ?? []) offerPoint(point);
  if (points.length) return { kind: "point", position: points[0].position };
  return sections.length ? { kind: "section", position: sections[0].position } : null;
}
