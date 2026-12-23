// @ts-check
/// <reference lib="deno.ns" />

import { createDraft, displayRange, normaliseColor } from "../../src/map_to_uvtt/static/draft.js";

/** @param {unknown} condition @param {string} [message] */
function assert(condition, message = "assertion failed") {
  if (!condition) throw new Error(message);
}

/**
 * @template T
 * @param {T | null | undefined} value
 * @param {string} [message]
 * @returns {T}
 */
function must(value, message = "expected value") {
  if (value === null || value === undefined) throw new Error(message);
  return value;
}

/** @param {unknown} actual @param {unknown} expected @param {string} [message] */
function assertEquals(actual, expected, message) {
  const a = JSON.stringify(actual);
  const b = JSON.stringify(expected);
  if (a !== b) throw new Error(message ?? `expected ${b}, got ${a}`);
}

const PPG = 100;

/**
 * Helper to build pointer coordinates from grid squares at scale 1.
 * @param {number} gx
 * @param {number} gy
 * @param {{ clientX?: number, clientY?: number, scale?: number, altKey?: boolean, snapEnabled?: boolean }} [opts]
 */
function at(gx, gy, opts = {}) {
  const x = gx * PPG;
  const y = gy * PPG;
  return {
    x,
    y,
    clientX: opts.clientX ?? x,
    clientY: opts.clientY ?? y,
    scale: opts.scale ?? 1,
    altKey: opts.altKey ?? false,
    snapEnabled: opts.snapEnabled ?? true,
  };
}

/**
 * @param {ReturnType<typeof createDraft>} draft
 * @param {ReturnType<typeof at>} point
 */
function click(draft, point) {
  draft.pointerDown(point);
  return draft.pointerUp(point);
}

function detectedFixture() {
  return {
    structural_walls: [
      { points: /** @type {[number, number][]} */ ([[1, 1], [3, 1]]), source: "detector" },
      { points: /** @type {[number, number][]} */ ([[4, 1], [7, 1]]), source: "detector" },
    ],
    object_outlines: [
      { points: /** @type {[number, number][]} */ ([[2, 4], [3, 4], [3, 5], [2, 5], [2, 4]]), source: "detector" },
    ],
    portals: [
      {
        position: /** @type {[number, number]} */ ([3.5, 1]),
        bounds: /** @type {[[number, number], [number, number]]} */ ([[3, 1], [4, 1]]),
        closed: true,
        source: "detector",
        wall_ends: [true, true],
      },
    ],
    lights: [
      { position: /** @type {[number, number]} */ ([5, 4]), range: 6, intensity: 1, color: "ffffb450", shadows: true },
    ],
    auto_strategy: "floor-boundary",
    strategy_used: "floor-boundary",
  };
}

Deno.test("loadDetected joins detector-cut walls and prepares cut export payload", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());

  const data = must(draft.data());
  assertEquals(data.structural.length, 1, "joined into one whole wall");
  assertEquals(data.structural[0].points, [[1, 1], [3, 1], [4, 1], [7, 1]]);
  assertEquals(draft.cutWalls().length, 2, "portal cuts structural wall back into 2 drawn pieces");

  const payload = must(draft.exportPayload());
  assertEquals(payload.structural_walls.length, 2);
  assertEquals(payload.portals[0].freestanding, false);
  assertEquals(payload.target, "smoke");
});

Deno.test("dragging a glued portal end moves its wall end and clears both sign-offs", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());
  draft.toggleSignOff("walls");
  draft.toggleSignOff("portals");
  draft.toggleSignOff("lights");
  assert(draft.isSignedOff());

  const start = at(3, 1);
  const down = draft.pointerDown(start);
  assert(down.draggingFeature);
  draft.pointerMove(at(2.5, 1, { snapEnabled: false }));
  const up = draft.pointerUp(at(2.5, 1, { snapEnabled: false }));
  assert(up.changed);

  const data = must(draft.data());
  assertEquals(data.portals[0].bounds[0], [2.5, 1]);
  assertEquals(data.structural[0].points[1], [2.5, 1], "glued doorway end moved with portal end");
  assertEquals(draft.signedOff(), { walls: false, portals: false, lights: true });
  assertEquals(draft.undoLabel(), "move portal");
});

Deno.test("holding Alt while dragging a glued portal end releases the wall end", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());

  draft.pointerDown(at(3, 1));
  draft.pointerMove(at(2.5, 2, { altKey: true, snapEnabled: false }));
  draft.pointerUp(at(2.5, 2, { altKey: true, snapEnabled: false }));

  const data = must(draft.data());
  assertEquals(data.portals[0].bounds[0], [2.5, 2]);
  assertEquals(data.structural[0].points[1], [3, 1], "wall point stays put when Alt detaches");
});

Deno.test("dragging a wall point keeps hosted portals on the wall", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, {
    structural_walls: [
      { points: /** @type {[number, number][]} */ ([[1, 1], [6, 1]]), source: "detector" },
    ],
    object_outlines: [],
    portals: [
      {
        position: /** @type {[number, number]} */ ([3.5, 1]),
        bounds: /** @type {[[number, number], [number, number]]} */ ([[3, 1], [4, 1]]),
        closed: true,
        source: "detector",
      },
    ],
    lights: [],
    auto_strategy: "floor-boundary",
    strategy_used: "floor-boundary",
  });
  draft.toggleSignOff("walls");
  draft.toggleSignOff("portals");

  draft.pointerDown(at(6, 1));
  draft.pointerMove(at(6, 3, { snapEnabled: false }));
  draft.pointerUp(at(6, 3, { snapEnabled: false }));

  const data = must(draft.data());
  assertEquals(draft.portalHost(data.portals[0]), "on Wall 1");
  assertEquals(draft.signedOff().walls, false);
  assertEquals(draft.signedOff().portals, false);
});

Deno.test("split uses the wall pick distance at the current zoom", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());
  click(draft, at(2, 1));
  draft.setTool("split");
  assertEquals(click(draft, at(2, 1.06, { scale: 2 })).changed, false); // 12 screen pixels
  draft.setTool("split");
  assertEquals(click(draft, at(2, 1.06)).changed, true); // 6 screen pixels
});

Deno.test("split wall rejects cuts through a hosted portal and allows cuts outside it", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, {
    structural_walls: [
      { points: /** @type {[number, number][]} */ ([[1, 1], [8, 1]]), source: "detector" },
    ],
    object_outlines: [],
    portals: [
      {
        position: /** @type {[number, number]} */ ([4.5, 1]),
        bounds: /** @type {[[number, number], [number, number]]} */ ([[4, 1], [5, 1]]),
        closed: true,
        source: "detector",
      },
    ],
    lights: [],
    auto_strategy: "floor-boundary",
    strategy_used: "floor-boundary",
  });
  const data = must(draft.data());

  // Select structural wall and attempt split inside portal span (x = 4.5)
  draft.select({ kind: "wall", layer: "structural", wall: data.structural[0], point: -1 });
  draft.setTool("split");
  const blocked = click(draft, at(4.5, 1));
  assertEquals(blocked.changed, false);
  assertEquals(data.structural.length, 1, "wall stays intact when split would free a portal");

  // Split safely outside the portal span (x = 2)
  draft.select({ kind: "wall", layer: "structural", wall: data.structural[0], point: -1 });
  draft.setTool("split");
  const split = click(draft, at(2, 1));
  assertEquals(split.changed, true);
  assertEquals(data.structural.length, 2);
});

Deno.test("sign-off invalidation distinguishes freestanding vs hosted portals and light edits", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, {
    structural_walls: [
      { points: /** @type {[number, number][]} */ ([[1, 1], [5, 1]]), source: "detector" },
    ],
    object_outlines: [],
    portals: [
      {
        position: /** @type {[number, number]} */ ([3, 5]),
        bounds: /** @type {[[number, number], [number, number]]} */ ([[2.5, 5], [3.5, 5]]),
        closed: true,
        source: "gm-drawn",
      },
    ],
    lights: [
      { position: /** @type {[number, number]} */ ([2, 2]), range: 6, intensity: 1, color: "ffffb450", shadows: true },
    ],
    auto_strategy: "floor-boundary",
    strategy_used: "floor-boundary",
  });
  draft.toggleSignOff("walls");
  draft.toggleSignOff("portals");
  draft.toggleSignOff("lights");

  const data = must(draft.data());
  assertEquals(draft.portalHost(data.portals[0]), "freestanding");

  // Deleting a freestanding portal leaves walls signed off
  draft.select({ kind: "portal", portal: data.portals[0], end: -1 });
  assert(draft.deleteSelection());
  assertEquals(draft.signedOff(), { walls: true, portals: false, lights: true });

  // Light edits validate range/color and convert Smoke feet -> squares
  const light = data.lights[0];
  assertEquals(draft.editLight(light, { rangeDisplay: -1 }), false);
  assertEquals(draft.editLight(light, { color: "not-a-color" }), false);
  assertEquals(draft.editLight(light, { rangeDisplay: 25, color: "#112233" }), true);
  assertEquals(light.range, 5);
  assertEquals(light.color, "ff112233");
  assertEquals(draft.signedOff().lights, false);

  assertEquals(displayRange(5, draft.settings()), { label: "Range (feet)", value: 25 });
  assertEquals(normaliseColor("#AbCdEf"), "ffabcdef");
});

Deno.test("undo and redo restore state, re-select changed feature, and cap at 100 steps", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());

  // Draw a new wall via wall tool
  draft.setTool("wall");
  click(draft, at(1, 3, { snapEnabled: false }));
  click(draft, at(4, 3, { snapEnabled: false }));
  assert(draft.finishWall());
  assertEquals(draft.data()?.structural.length, 2);
  assertEquals(draft.undoLabel(), "add wall");

  const undone = draft.undo();
  assertEquals(undone, { category: "walls" });
  assertEquals(draft.data()?.structural.length, 1);
  assertEquals(draft.redoLabel(), "add wall");

  const redone = draft.redo();
  assertEquals(redone, { category: "walls" });
  assertEquals(draft.data()?.structural.length, 2);
  assertEquals(draft.selection()?.kind, "wall");

  // Push > 100 toggles and verify the promised 100-step history cap
  for (let i = 0; i < 115; i++) {
    draft.toggleSignOff("lights");
  }
  let count = 0;
  while (draft.undo() !== null) count += 1;
  assertEquals(count, 100);
});

Deno.test("loadSaved migrates legacy detector-only autosaves without reinterpreting edited or signed-off ones", () => {
  const draft = createDraft();
  assertEquals(draft.loadSaved(null), false);
  assertEquals(draft.loadSaved({ pixelsPerGrid: 0, draft: {} }), false);

  // Legacy detector-only save without wallFormat gets joined and inherits outlinesAsWalls
  const legacyDetector = {
    pixelsPerGrid: PPG,
    outlinesAsWalls: true,
    signedOff: { walls: false, portals: false, lights: false },
    draft: {
      structural: detectedFixture().structural_walls,
      outlines: [],
      portals: detectedFixture().portals,
      lights: [],
      autoStrategy: "floor-boundary",
      strategyUsed: "floor-boundary",
    },
  };
  assertEquals(draft.loadSaved(legacyDetector), true);
  assertEquals(draft.data()?.structural.length, 1, "legacy detector walls joined at portal");
  assertEquals(draft.settings().outlinesAsWalls, true);

  // Unsigned legacy save with a GM-edited wall is NOT re-joined
  const legacyEditedUnsigned = {
    pixelsPerGrid: PPG,
    signedOff: { walls: false, portals: false, lights: false },
    draft: {
      structural: [
        { points: [[1, 1], [3, 1]], source: "detector" },
        { points: [[4, 1], [7, 1]], source: "gm-edited" },
      ],
      outlines: [],
      portals: detectedFixture().portals,
      lights: [],
      autoStrategy: "floor-boundary",
      strategyUsed: "floor-boundary",
    },
  };
  assertEquals(draft.loadSaved(legacyEditedUnsigned), true);
  assertEquals(draft.data()?.structural.length, 2, "unsigned GM-edited legacy walls preserved as-is");

  // Detector-only legacy save with walls already signed off is NOT re-joined
  const legacySignedOff = {
    pixelsPerGrid: PPG,
    signedOff: { walls: true, portals: false, lights: false },
    draft: {
      structural: detectedFixture().structural_walls,
      outlines: [],
      portals: detectedFixture().portals,
      lights: [],
      autoStrategy: "floor-boundary",
      strategyUsed: "floor-boundary",
    },
  };
  assertEquals(draft.loadSaved(legacySignedOff), true);
  assertEquals(draft.data()?.structural.length, 2, "signed-off legacy walls preserved as-is");
});

Deno.test("drawing wall snaps to existing point unless Alt skips snapping", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());
  draft.setTool("wall");

  // Near (1, 1) within snap radius (8px at scale 1, PPG=100 => 0.08 grid): snaps without Alt
  click(draft, at(1.03, 1.02, { snapEnabled: true, altKey: false }));
  // Near (7, 1) ALSO inside snap radius, but Alt bypasses snapping to keep exact coordinates
  click(draft, at(6.97, 1.02, { snapEnabled: true, altKey: true }));
  assertEquals(draft.drawing(), [[1, 1], [6.97, 1.02]]);

  assert(draft.undoDrawingPoint());
  assertEquals(draft.drawing(), [[1, 1]]);
  click(draft, at(6.96, 1.03, { snapEnabled: true, altKey: true }));
  assert(draft.finishWall());
  assertEquals(draft.data()?.structural[1].points, [[1, 1], [6.96, 1.03]]);
});

Deno.test("switching a wall to a hidden layer clears selection and frees hosted portals", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());
  const data = must(draft.data());
  draft.setVisible("outlines", false);
  draft.select({ kind: "wall", layer: "structural", wall: data.structural[0], point: -1 });

  assert(draft.switchWallLayer("outlines"));
  assertEquals(draft.selection(), null, "selection clears when moved to hidden layer");
  assertEquals(draft.portalHost(data.portals[0]), "freestanding");
});

Deno.test("finishing a wall on a hidden structural layer adds the wall without selecting it", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());
  draft.setVisible("structural", false);
  draft.setTool("wall");
  click(draft, at(1, 3, { snapEnabled: false }));
  click(draft, at(4, 3, { snapEnabled: false }));

  assert(draft.finishWall());
  assertEquals(draft.data()?.structural.length, 2);
  assertEquals(draft.selection(), null, "hidden structural wall must not stay selected");
});

Deno.test("rejected composite light edit is atomic and leaves sign-off, snapshot, and history intact", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, detectedFixture());
  draft.toggleSignOff("walls");
  draft.toggleSignOff("portals");
  draft.toggleSignOff("lights");

  const data = must(draft.data());
  const light = data.lights[0];
  const beforeSnapshot = draft.snapshot();
  const beforePayload = draft.exportPayload();
  const beforeUndo = draft.undoLabel();

  assertEquals(draft.editLight(light, { rangeDisplay: 25, color: "not-a-color" }), false);
  assertEquals(light.range, 6, "range stays unchanged when another field fails validation");
  assertEquals(draft.signedOff().lights, true, "lights sign-off stays intact on rejected edit");
  assertEquals(draft.snapshot(), beforeSnapshot, "snapshot stays unchanged on rejected edit");
  assertEquals(draft.exportPayload(), beforePayload, "export payload stays unchanged on rejected edit");
  assertEquals(draft.undoLabel(), beforeUndo, "history records no step on rejected edit");
});

Deno.test("undo during an active wall drag cancels the drag and never deletes an unrelated wall", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, {
    structural_walls: [
      { points: /** @type {[number, number][]} */ ([[1, 1], [4, 1]]), source: "detector" },
      { points: /** @type {[number, number][]} */ ([[1, 5], [4, 5]]), source: "detector" },
    ],
    object_outlines: [],
    portals: [],
    lights: [],
    auto_strategy: "floor-boundary",
    strategy_used: "floor-boundary",
  });
  draft.toggleSignOff("lights");

  // Begin dragging wall 1's first point, then undo mid-drag before pointerUp
  const down = draft.pointerDown(at(1, 1));
  assert(down.draggingFeature);
  draft.pointerMove(at(2, 2, { snapEnabled: false }));
  assertEquals(draft.undo(), { category: "lights" });

  // Releasing the pointer after undo must NOT commit or select a stale pre-undo wall
  const up = draft.pointerUp(at(2, 2, { snapEnabled: false }));
  assertEquals(up.changed, false);
  assertEquals(draft.deleteSelection(), false);

  const data = must(draft.data());
  assertEquals(data.structural.length, 2, "neither wall is deleted by stale selection");
  assertEquals(data.structural[0].points, [[1, 1], [4, 1]]);
  assertEquals(data.structural[1].points, [[1, 5], [4, 5]]);
});

Deno.test("switching tools mid-drag commits the drag, clears sign-off, and records undo history", () => {
  const draft = createDraft();
  draft.loadDetected(PPG, {
    structural_walls: [
      { points: /** @type {[number, number][]} */ ([[1, 1], [4, 1]]), source: "detector" },
    ],
    object_outlines: [],
    portals: [],
    lights: [],
    auto_strategy: "floor-boundary",
    strategy_used: "floor-boundary",
  });
  draft.toggleSignOff("walls");
  assertEquals(draft.signedOff().walls, true);

  draft.pointerDown(at(1, 1));
  draft.pointerMove(at(2, 2, { snapEnabled: false }));
  assertEquals(draft.setTool("light"), true, "setTool reports that it committed an active drag");

  const data = must(draft.data());
  assertEquals(data.structural[0].points[0], [2, 2]);
  assertEquals(draft.signedOff().walls, false, "walls sign-off cleared when mid-drag edit commits");
  assertEquals(draft.undoLabel(), "move wall", "mid-drag edit is recorded in undo history");

  // Moving and releasing 1px from original pointerDown must neither pan nor activate the new light tool
  assertEquals(draft.pointerMove(at(1.01, 1, { snapEnabled: false })), { handled: true, moved: false });
  assertEquals(draft.pointerUp(at(1.01, 1, { snapEnabled: false })), { changed: false, panned: false });
  assertEquals(data.lights.length, 0, "interrupted drag release does not place a light");
  assertEquals(draft.undoLabel(), "move wall");

  // Undoing restores pre-drag coordinates and sign-off
  assertEquals(draft.undo(), { category: "walls" });
  assertEquals(must(draft.data()).structural[0].points[0], [1, 1]);
  assertEquals(draft.signedOff().walls, true);
});
