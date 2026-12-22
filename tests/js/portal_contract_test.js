// @ts-check
/// <reference lib="deno.ns" />

import { createDraft } from "../../src/enrich_uvtt/static/draft.js";
import contract from "../fixtures/portal_cut_contract.json" with { type: "json" };

/** @param {unknown} actual @param {unknown} expected @param {string} [message] */
function assertEquals(actual, expected, message) {
  const a = JSON.stringify(actual);
  const b = JSON.stringify(expected);
  if (a !== b) throw new Error(message ?? `expected ${b}, got ${a}`);
}

/** @param {number[][][]} lines */
function normalisePolylines(lines) {
  const out = lines.map((line) => {
    const pts = line.map(([x, y]) => [Math.round(x * 1e4) / 1e4, Math.round(y * 1e4) / 1e4]);
    const rev = [...pts].reverse();
    return JSON.stringify(pts) <= JSON.stringify(rev) ? pts : rev;
  });
  return out.sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b)));
}

/**
 * Mirrors draft.py's open-end tagging so round-trip fixtures exercise joinAtPortals identically.
 * @param {number[][][]} walls
 * @param {number[][]} bounds
 */
function wallEndsFor(walls, bounds) {
  const openEnds = new Set();
  for (const wall of walls) {
    const first = wall[0];
    const last = wall[wall.length - 1];
    if (first[0] === last[0] && first[1] === last[1]) continue;
    openEnds.add(`${first[0]},${first[1]}`);
    openEnds.add(`${last[0]},${last[1]}`);
  }
  return bounds.map(([x, y]) => openEnds.has(`${x},${y}`));
}

/**
 * @param {number[][][]} walls
 * @param {number[][][]} portals
 * @param {string} source
 * @param {number[][][]} originalWalls
 * @param {boolean[]} [freestandingFlags]
 */
function runExport(walls, portals, source, originalWalls, freestandingFlags) {
  const draft = createDraft();
  draft.loadDetected(100, {
    structural_walls: walls.map((points) => ({
      points: /** @type {[number, number][]} */ (points.map(([x, y]) => [x, y])),
      source,
    })),
    object_outlines: [],
    portals: portals.map(([a, b], i) => ({
      position: /** @type {[number, number]} */ ([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]),
      bounds: /** @type {[[number, number], [number, number]]} */ ([[a[0], a[1]], [b[0], b[1]]]),
      closed: true,
      source,
      ...(freestandingFlags ? { freestanding: freestandingFlags[i] } : {}),
      wall_ends: wallEndsFor(originalWalls, [a, b]),
    })),
    lights: [],
    auto_strategy: "floor-boundary",
    strategy_used: "floor-boundary",
  });
  const payload = draft.exportPayload();
  if (!payload) throw new Error("expected export payload");
  return payload;
}

for (const item of contract.cases) {
  const portalBounds = "expected_portal_bounds" in item && item.expected_portal_bounds
    ? item.expected_portal_bounds
    : item.portals;

  Deno.test(`portal cut contract (JS direct whole walls): ${item.name}`, () => {
    const payload = runExport(item.walls, portalBounds, "gm-drawn", item.walls);
    assertEquals(
      payload.portals.map((p) => p.freestanding),
      item.expected_freestanding,
      `${item.name}: freestanding mismatch`,
    );
    assertEquals(
      normalisePolylines(payload.structural_walls.map((w) => w.points)),
      normalisePolylines(item.expected_drawn_walls),
      `${item.name}: cut walls mismatch`,
    );
  });

  Deno.test(`portal cut contract (JS detector->editor round trip): ${item.name}`, () => {
    const payload = runExport(
      item.expected_editor_walls,
      portalBounds,
      "detector",
      item.walls,
      item.expected_freestanding,
    );
    assertEquals(
      payload.portals.map((p) => p.freestanding),
      item.expected_freestanding,
      `${item.name}: round-trip freestanding mismatch`,
    );
    assertEquals(
      normalisePolylines(payload.structural_walls.map((w) => w.points)),
      normalisePolylines(item.expected_drawn_walls),
      `${item.name}: round-trip cut walls mismatch`,
    );
  });
}
