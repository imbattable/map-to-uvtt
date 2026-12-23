// @ts-check

import { PICK_PX, candidatesAt, sameTarget } from "./pick.js";
import {
  ON_WALL,
  cutWall,
  cutWalls,
  endPoint,
  gluedEndsAt,
  hostOf,
  joinAtPortals,
  locate,
  nearestWall,
  releaseHealedEnds,
} from "./portal_wall.js";
import { snapTarget } from "./snap.js";
import {
  DRAWN,
  EDITED,
  dedupe,
  deletePoint,
  isClosed,
  movePoint,
  roundGrid,
  splitWall,
} from "./wall_edit.js";

/** @typedef {import("./wall_edit.js").Wall} Wall */
/** @typedef {import("./pick.js").WallLayer} WallLayer */
/** @typedef {import("./pick.js").Selection} Selection */
/** @typedef {import("./pick.js").Visible} Visible */
/** @typedef {import("./snap.js").SnapTarget} SnapTarget */
/** @typedef {[number, number]} Point */
/** @typedef {"walls" | "portals" | "lights"} Category */
/** @typedef {"select" | "wall" | "portal" | "light" | "split"} Tool */
/** @typedef {"smoke" | "foundry"} ExportTarget */
/**
 * @typedef {{
 *   position: Point,
 *   bounds: [Point, Point],
 *   closed: boolean,
 *   source: string,
 *   freestanding?: boolean,
 *   wall_ends?: boolean[],
 * }} Portal
 */
/**
 * @typedef {{
 *   position: Point,
 *   range: number,
 *   intensity: number,
 *   color: string,
 *   shadows: boolean,
 * }} Light
 */
/**
 * @typedef {{
 *   target: ExportTarget,
 *   feetPerSquare: number,
 *   bakedLighting: boolean,
 *   ambientLight: string,
 *   outlinesAsWalls: boolean,
 * }} Settings
 */
/**
 * @typedef {{
 *   structural: Wall[],
 *   outlines: Wall[],
 *   portals: Portal[],
 *   lights: Light[],
 *   autoStrategy: string,
 *   strategyUsed: string,
 * }} DraftData
 */
/**
 * @typedef {{
 *   x: number,
 *   y: number,
 *   clientX: number,
 *   clientY: number,
 *   scale: number,
 *   altKey: boolean,
 *   snapEnabled: boolean,
 * }} PointerInput
 */

export { DRAWN, sameTarget };

export const CATEGORIES = /** @type {const} */ (["walls", "portals", "lights"]);
export const MAX_HISTORY = 100;
const MIN_PORTAL = 0.1;
const DRAG_THRESHOLD_PX = 4;

/** @returns {Settings} */
export function defaultSettings() {
  return {
    target: "smoke",
    feetPerSquare: 5,
    bakedLighting: true,
    ambientLight: "ffffffff",
    outlinesAsWalls: false,
  };
}

/**
 * @param {number} squares
 * @param {Settings} settings
 * @returns {{ label: string, value: number }}
 */
export function displayRange(squares, settings) {
  if (settings.target === "foundry") return { label: "Range (squares)", value: squares };
  return { label: "Range (feet)", value: Math.round(squares * settings.feetPerSquare) };
}

/**
 * @param {number} value range as shown by {@link displayRange}
 * @param {Settings} settings
 * @returns {number} range in squares
 */
export function squaresFromDisplay(value, settings) {
  return settings.target === "foundry" ? value : value / settings.feetPerSquare;
}

/** @param {Settings} settings */
export function exportSettings(settings) {
  return {
    target: settings.target,
    feet_per_square: settings.feetPerSquare,
    baked_lighting: settings.bakedLighting,
    ambient_light: settings.ambientLight,
    outlines_as_walls: settings.outlinesAsWalls,
  };
}

/**
 * @param {string} text
 * @returns {string | null} `ffRRGGBB`, or null when the text is not a colour
 */
export function normaliseColor(text) {
  const hex = text.trim().replace(/^#/, "").toLowerCase();
  if (/^[0-9a-f]{6}$/.test(hex)) return `ff${hex}`;
  if (/^[0-9a-f]{8}$/.test(hex)) return hex;
  return null;
}

/** @param {number} value */
const num = (value) => String(Math.round(value * 1000) / 1000);

/** @param {Point} a @param {Point} b @returns {Portal} */
function newPortal(a, b) {
  return {
    position: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2],
    bounds: [a, b],
    closed: true,
    source: DRAWN,
  };
}

/** @param {Portal} portal */
function markPortalEdited(portal) {
  if (portal.source === "detector") portal.source = EDITED;
}

/** @param {Portal} portal @param {number} gx @param {number} gy */
function movePortal(portal, gx, gy) {
  const dx = gx - portal.position[0];
  const dy = gy - portal.position[1];
  portal.bounds = [
    [portal.bounds[0][0] + dx, portal.bounds[0][1] + dy],
    [portal.bounds[1][0] + dx, portal.bounds[1][1] + dy],
  ];
  portal.position = [gx, gy];
  markPortalEdited(portal);
}

/** @param {Portal} portal @param {number} end @param {Point} point */
function setPortalEnd(portal, end, point) {
  portal.bounds[end] = point;
  const [[ax, ay], [bx, by]] = portal.bounds;
  portal.position = [(ax + bx) / 2, (ay + by) / 2];
  markPortalEdited(portal);
}

/** @param {number} gx @param {number} gy @returns {Light} */
function newLight(gx, gy) {
  return { position: [gx, gy], range: 8, intensity: 1, color: "ffffb450", shadows: true };
}

/** @param {Selection} target */
export function layerOf(target) {
  if (target.kind === "wall") return target.layer;
  return target.kind === "portal" ? "portals" : "lights";
}

/**
 * The longest visible section of drawn wall pieces clipped to a viewport in grid squares.
 * @param {Wall[]} pieces
 * @param {{ left: number, right: number, top: number, bottom: number }} viewport
 */
export function visibleSection(pieces, { left, right, top, bottom }) {
  let best = null;
  let longest = 0;
  for (const { points } of pieces) {
    for (let i = 1; i < points.length; ++i) {
      const [x, y] = points[i - 1];
      const dx = points[i][0] - x;
      const dy = points[i][1] - y;
      let from = 0;
      let to = 1;
      for (const [start, delta, min, max] of [[x, dx, left, right], [y, dy, top, bottom]]) {
        if (delta === 0) {
          if (start < min || start > max) to = -1;
        } else {
          const a = (min - start) / delta;
          const b = (max - start) / delta;
          from = Math.max(from, Math.min(a, b));
          to = Math.min(to, Math.max(a, b));
        }
      }
      const length = (to - from) * Math.hypot(dx, dy);
      if (length <= longest) continue;
      longest = length;
      const a = x + from * dx;
      const b = x + to * dx;
      best = { left: Math.min(a, b), right: Math.max(a, b), y: y + (from + to) / 2 * dy };
    }
  }
  return best;
}

/**
 * Deep in-process Draft module: owns the GM's working Draft, gesture invariants,
 * Sign-off invalidation, 100-step undo/redo history, autosave migration, and export payload.
 */
export function createDraft() {
  let pixelsPerGrid = 0;
  /** @type {DraftData | null} */
  let data = null;
  /** @type {Record<Category, boolean>} */
  const signedOff = { walls: false, portals: false, lights: false };
  const settings = defaultSettings();
  /** @type {Visible} */
  const visible = { structural: true, outlines: true, portals: true, lights: true };
  /** @type {Selection | null} */
  let selection = null;
  /** @type {Tool} */
  let tool = "select";
  /** @type {Point[]} */
  let drawing = [];
  /** @type {{ point: Point, wall: Wall | null } | null} */
  let portalStart = null;
  /** @type {SnapTarget | null} */
  let snap = null;
  /** @type {Set<Portal>} */
  let hosted = new Set();

  /** @type {Selection | null} */
  let dragTarget = null;
  let dragMoved = false;
  let suppressPointerUp = false;
  let downAt = { x: 0, y: 0 };
  /** @type {Map<Wall, Portal[]>} */
  const dragRiders = new Map();
  /** @type {ReturnType<typeof gluedEndsAt>} */
  let gluedEnds = [];
  let movedGluedEnd = false;

  /** @type {{ label: string, category: Category | null, snapshot: string }[]} */
  let historyEntries = [];
  let historyIndex = -1;
  let exportedSnapshot = "";

  function draftState() {
    return { pixelsPerGrid, draft: data, signedOff, settings };
  }

  function snapshot() {
    return JSON.stringify(draftState());
  }

  function resetHistory() {
    historyEntries = [{ label: "", category: null, snapshot: snapshot() }];
    historyIndex = 0;
  }

  function clearHistory() {
    historyEntries = [];
    historyIndex = -1;
  }

  /** @param {string} label @param {Category | null} category */
  function pushStep(label, category) {
    const snapText = snapshot();
    if (historyIndex < 0 || historyEntries[historyIndex].snapshot === snapText) return;
    historyEntries = historyEntries.slice(0, historyIndex + 1);
    historyEntries.push({ label, category, snapshot: snapText });
    if (historyEntries.length > MAX_HISTORY + 1) historyEntries.shift();
    historyIndex = historyEntries.length - 1;
  }

  function hostedPortals() {
    return new Set(data ? data.portals.filter((portal) => hostOf(portal, data?.structural ?? [])) : []);
  }

  function syncInvariants() {
    if (!data) {
      hosted = new Set();
      return;
    }
    releaseHealedEnds([...data.structural, ...data.outlines], data.portals);
    hosted = hostedPortals();
  }

  function clampSelectionToVisible() {
    if (selection && !visible[layerOf(selection)]) selection = null;
  }

  /** @param {...Category} categories */
  function clearSignOff(...categories) {
    for (const category of categories) signedOff[category] = false;
  }

  /** @param {Portal} portal @param {boolean} [wallEndMoved] */
  function portalChanged(portal, wallEndMoved = false) {
    if (wallEndMoved || (data && (hosted.has(portal) || hostOf(portal, data.structural)))) {
      clearSignOff("portals", "walls");
    } else {
      clearSignOff("portals");
    }
  }

  /** @param {Wall} wall */
  function portalsOn(wall) {
    return data ? data.portals.filter((portal) => hostOf(portal, data?.structural ?? []) === wall) : [];
  }

  /** @param {Wall} wall @param {Portal[]} portals */
  function keepPortalsOn(wall, portals) {
    for (const portal of portals) {
      portal.bounds.forEach(([x, y], end) => {
        const [nx, ny] = locate(wall, x, y).point;
        if (nx === x && ny === y) return;
        setPortalEnd(portal, end, [nx, ny]);
        clearSignOff("portals");
      });
    }
  }

  /** @param {string} label */
  function commitWallEdit(label) {
    clearSignOff("walls");
    const now = hostedPortals();
    if (now.size !== hosted.size || [...now].some((portal) => !hosted.has(portal))) {
      clearSignOff("portals");
    }
    syncInvariants();
    pushStep(label, "walls");
  }

  /** @param {number} x @param {number} y @returns {Point} */
  function toGrid(x, y) {
    return [roundGrid(x / pixelsPerGrid), roundGrid(y / pixelsPerGrid)];
  }

  /** @param {number} x @param {number} y @param {number} scale */
  function candidatesNear(x, y, scale) {
    if (!data || pixelsPerGrid <= 0) return [];
    return candidatesAt(data, visible, x, y, pixelsPerGrid, scale);
  }

  /**
   * @param {number} x
   * @param {number} y
   * @param {number} scale
   * @param {boolean} altKey
   * @param {boolean} snapEnabled
   */
  function computeSnap(x, y, scale, altKey, snapEnabled) {
    if (!data || altKey || !snapEnabled || pixelsPerGrid <= 0) return null;
    /** @type {Parameters<typeof snapTarget>[6]} */
    let options;
    if (dragTarget?.kind === "wall") options = { skipWall: dragTarget.wall };
    else if (dragTarget?.kind === "portal" && dragTarget.end >= 0) {
      options = {
        skipPortal: dragTarget.portal,
        movingPoints: new Set(gluedEnds.map(({ wall, index }) => wall.points[index])),
      };
    } else if (tool === "wall" && !dragTarget) options = { extraPoints: drawing };
    else if (tool === "portal") options = {};
    else return null;
    return snapTarget(data, visible, x, y, pixelsPerGrid, scale, options);
  }

  /** @param {PointerInput} input @returns {Point} */
  function snappedPoint(input) {
    snap = computeSnap(input.x, input.y, input.scale, input.altKey, input.snapEnabled);
    return snap?.position ?? toGrid(input.x, input.y);
  }

  /**
   * @template T
   * @param {T[]} now
   * @param {T[]} before
   */
  function firstChanged(now, before) {
    return now.find((item, i) => JSON.stringify(item) !== JSON.stringify(before[i]));
  }

  /** @param {boolean} [interrupt] */
  function clearDrag(interrupt = false) {
    if (interrupt && dragTarget !== null) suppressPointerUp = true;
    dragTarget = null;
    dragMoved = false;
    gluedEnds = [];
    movedGluedEnd = false;
    dragRiders.clear();
    snap = null;
  }

  /** @param {"undo" | "redo"} direction */
  function travel(direction) {
    if (!data) return null;
    /** @type {{ category: Category | null, before: string, snapshot: string } | null} */
    let entry = null;
    if (direction === "undo") {
      if (historyIndex <= 0) return null;
      const { category, snapshot: before } = historyEntries[historyIndex];
      historyIndex -= 1;
      entry = { category, before, snapshot: historyEntries[historyIndex].snapshot };
    } else {
      if (historyIndex < 0 || historyIndex >= historyEntries.length - 1) return null;
      const before = historyEntries[historyIndex].snapshot;
      historyIndex += 1;
      entry = {
        category: historyEntries[historyIndex].category,
        before,
        snapshot: historyEntries[historyIndex].snapshot,
      };
    }
    clearDrag(true);
    const next = JSON.parse(entry.snapshot);
    const before = JSON.parse(entry.before);
    pixelsPerGrid = next.pixelsPerGrid;
    data = next.draft;
    Object.assign(signedOff, next.signedOff);
    Object.assign(settings, defaultSettings(), next.settings);
    selection = null;
    const category = entry.category;
    if (category && data) {
      if (category === "walls") {
        /** @type {WallLayer[]} */
        const layers = data.outlines.length > before.draft.outlines.length
          ? ["outlines", "structural"]
          : ["structural", "outlines"];
        for (const layer of layers) {
          const wall = firstChanged(data[layer], before.draft[layer]);
          if (wall) {
            selection = { kind: "wall", layer, wall, point: -1 };
            break;
          }
        }
      } else if (category === "portals") {
        const portal = firstChanged(data.portals, before.draft.portals);
        if (portal) selection = { kind: "portal", portal, end: -1 };
      } else if (category === "lights") {
        const light = firstChanged(data.lights, before.draft.lights);
        if (light) selection = { kind: "light", light };
      }
    }
    clampSelectionToVisible();
    syncInvariants();
    return { category };
  }

  function commitActiveDrag() {
    const target = dragTarget;
    const moved = dragMoved;
    const wallEndMoved = movedGluedEnd;
    clearDrag();
    if (!data || !target || !moved) return false;
    if (target.kind === "wall") {
      selection = { ...target, point: -1 };
      commitWallEdit("move wall");
    } else if (target.kind === "portal") {
      portalChanged(target.portal, wallEndMoved);
      selection = { kind: "portal", portal: target.portal, end: -1 };
      syncInvariants();
      pushStep("move portal", "portals");
    } else if (target.kind === "light") {
      clearSignOff("lights");
      selection = target;
      syncInvariants();
      pushStep("move light", "lights");
    }
    clampSelectionToVisible();
    return true;
  }

  /** @param {Tool} next */
  function setTool(next) {
    const hadDrag = dragTarget !== null;
    const committed = commitActiveDrag();
    if (hadDrag) suppressPointerUp = true;
    tool = next;
    drawing = [];
    portalStart = null;
    snap = null;
    if (selection?.kind === "wall") selection.point = -1;
    clampSelectionToVisible();
    return committed;
  }

  function removeSelectedWall() {
    if (!data || selection?.kind !== "wall") return false;
    const list = selection.layer === "structural" ? data.structural : data.outlines;
    const index = list.indexOf(selection.wall);
    if (index < 0) {
      selection = null;
      return false;
    }
    list.splice(index, 1);
    selection = null;
    commitWallEdit("delete wall");
    return true;
  }

  function deleteSelection() {
    if (!data || !selection) return false;
    if (selection.kind === "light") {
      const { light } = selection;
      data.lights = data.lights.filter((item) => item !== light);
      selection = null;
      clearSignOff("lights");
      syncInvariants();
      pushStep("delete light", "lights");
      return true;
    }
    if (selection.kind === "portal") {
      const { portal } = selection;
      data.portals = data.portals.filter((item) => item !== portal);
      selection = null;
      portalChanged(portal);
      syncInvariants();
      pushStep("delete portal", "portals");
      return true;
    }
    return removeSelectedWall();
  }

  function deleteSelectedPoint() {
    if (!data || selection?.kind !== "wall" || selection.point < 0) return false;
    const index = selection.point;
    selection.point = -1;
    const riders = portalsOn(selection.wall);
    if (!deletePoint(selection.wall, index)) return removeSelectedWall();
    keepPortalsOn(selection.wall, riders);
    commitWallEdit("delete point");
    return true;
  }

  return {
    // --- Queries ---
    hasDraft: () => data !== null,
    data: () => data,
    pixelsPerGrid: () => pixelsPerGrid,
    settings: () => settings,
    signedOff: () => signedOff,
    isSignedOff: () => CATEGORIES.every((category) => signedOff[category]),
    visible: () => visible,
    selection: () => selection,
    tool: () => tool,
    drawing: () => drawing,
    portalStart: () => portalStart,
    snap: () => snap,
    isDraggingFeature: () => dragTarget !== null && dragMoved,
    isDirty: () => data !== null && (drawing.length > 0 || snapshot() !== exportedSnapshot),
    snapshot,
    undoLabel: () => (data && historyIndex > 0 ? historyEntries[historyIndex].label : null),
    redoLabel: () => (
      data && historyIndex >= 0 && historyIndex < historyEntries.length - 1
        ? historyEntries[historyIndex + 1].label
        : null
    ),
    /** @param {string} stateSnapshot */
    markExported(stateSnapshot) {
      exportedSnapshot = stateSnapshot;
    },
    cutWalls: () => (data ? cutWalls(data.structural, data.portals) : []),
    /** @param {Extract<Selection, { kind: "wall" }>} target */
    wallPieces(target) {
      return data && target.layer === "structural"
        ? cutWall(target.wall, data.portals, data.structural)
        : [target.wall];
    },
    /** @param {Wall} wall */
    pointCount: (wall) => wall.points.length - Number(isClosed(wall)),
    /** @param {Portal} portal */
    portalHost(portal) {
      if (!data) return "freestanding";
      const host = hostOf(portal, data.structural);
      return host ? `on Wall ${data.structural.indexOf(host) + 1}` : "freestanding";
    },
    /** @param {{ x: number, y: number } | null} cursorAt */
    previewWallSegment(cursorAt) {
      if (tool !== "wall" || drawing.length === 0 || !cursorAt || pixelsPerGrid <= 0) return null;
      return [drawing[drawing.length - 1], snap?.position ?? toGrid(cursorAt.x, cursorAt.y)];
    },
    gmLossSummary() {
      if (!data) return [];
      const editedWalls = [...data.structural, ...data.outlines].filter((w) => w.source !== "detector");
      const editedPortals = data.portals.filter((p) => p.source !== "detector");
      return [
        ...editedWalls.map((w) => `- ${w.points.map(([x, y]) => `(${x}, ${y})`).join(" ")}`),
        ...editedPortals.map((p) => {
          const [[ax, ay], [bx, by]] = p.bounds;
          return `- portal (${num(ax)}, ${num(ay)}) to (${num(bx)}, ${num(by)})`;
        }),
      ];
    },
    toAutosave() {
      if (!data) return null;
      return { ...draftState(), wallFormat: "whole" };
    },
    exportPayload() {
      if (!data) return null;
      const structural = data.structural;
      return {
        pixels_per_grid: pixelsPerGrid,
        structural_walls: cutWalls(structural, data.portals).map((w) => ({ points: w.points })),
        object_outlines: data.outlines.map((w) => ({ points: w.points })),
        portals: data.portals.map((portal) => ({
          bounds: portal.bounds,
          closed: portal.closed,
          freestanding: hostOf(portal, structural) === null,
        })),
        lights: data.lights ?? [],
        ...exportSettings(settings),
      };
    },

    // --- Lifecycle ---
    /** @param {number} size */
    setPixelsPerGrid(size) {
      pixelsPerGrid = size;
    },
    reset(keepHistory = false) {
      clearDrag(true);
      if (!keepHistory) exportedSnapshot = "";
      data = null;
      selection = null;
      setTool("select");
      settings.outlinesAsWalls = false;
      clearSignOff(...CATEGORIES);
      hosted = new Set();
      if (!keepHistory) clearHistory();
    },
    resetSettings() {
      Object.assign(settings, defaultSettings());
    },
    /**
     * @param {number} size
     * @param {{
     *   structural_walls: Wall[],
     *   object_outlines: Wall[],
     *   portals?: Portal[],
     *   lights?: Light[],
     *   auto_strategy: string,
     *   strategy_used: string,
     * }} result
     */
    loadDetected(size, result) {
      clearDrag(true);
      const hadPrevious = data !== null;
      if (hadPrevious) this.reset(true);
      pixelsPerGrid = size;
      const portals = result.portals ?? [];
      data = {
        structural: joinAtPortals(result.structural_walls, portals),
        outlines: result.object_outlines,
        portals,
        lights: result.lights ?? [],
        autoStrategy: result.auto_strategy,
        strategyUsed: result.strategy_used,
      };
      selection = null;
      clearSignOff(...CATEGORIES);
      syncInvariants();
      if (hadPrevious) pushStep("change grid", null);
      else resetHistory();
    },
    /** @param {any} saved */
    loadSaved(saved) {
      if (!saved?.draft || !(saved.pixelsPerGrid > 0)) return false;
      clearDrag(true);
      pixelsPerGrid = saved.pixelsPerGrid;
      const portals = saved.draft.portals ?? [];
      // Early saves did not distinguish cut from whole walls. Never reinterpret edits or sign-offs.
      const needsJoin = !saved.wallFormat && !saved.signedOff?.walls && !saved.signedOff?.portals &&
        [...saved.draft.structural, ...saved.draft.outlines, ...portals].every((f) => f.source === "detector");
      data = {
        ...saved.draft,
        structural: needsJoin ? joinAtPortals(saved.draft.structural, portals) : saved.draft.structural,
        portals,
        lights: saved.draft.lights ?? [],
      };
      const legacy = { outlinesAsWalls: saved.outlinesAsWalls === true };
      Object.assign(settings, defaultSettings(), legacy, saved.settings);
      Object.assign(signedOff, { walls: false, portals: false, lights: false }, saved.signedOff);
      selection = null;
      setTool("select");
      syncInvariants();
      resetHistory();
      return true;
    },
    /**
     * @param {{
     *   structural_walls: Wall[],
     *   object_outlines: Wall[],
     *   portals?: Portal[],
     *   strategy_used: string,
     * }} result
     */
    replaceWalls(result) {
      if (!data) return;
      clearDrag(true);
      data.portals = result.portals ?? [];
      data.structural = joinAtPortals(result.structural_walls, data.portals);
      data.outlines = result.object_outlines;
      data.strategyUsed = result.strategy_used;
      selection = null;
      clearSignOff("walls", "portals");
      syncInvariants();
      pushStep("switch wall strategy", "walls");
    },

    // --- Selection, tool, visibility, sign-off, settings ---
    setTool,
    /** @param {"structural" | "outlines" | "portals" | "lights"} layer @param {boolean} shown */
    setVisible(layer, shown) {
      visible[layer] = shown;
      clampSelectionToVisible();
    },
    /** @param {Selection | null} target */
    select(target) {
      selection = target;
      clampSelectionToVisible();
    },
    /** @param {Selection} target */
    selectFromInventory(target) {
      const layer = layerOf(target);
      if (!visible[layer]) visible[layer] = true;
      setTool("select");
      selection = target;
    },
    /** @param {number} x @param {number} y @param {number} scale @param {number} direction */
    cycleSelection(x, y, scale, direction) {
      const found = candidatesNear(x, y, scale);
      if (found.length === 0) return false;
      const at = found.findIndex((candidate) => sameTarget(candidate, selection));
      const next = at < 0 ? (direction > 0 ? 0 : found.length - 1) : at + direction;
      selection = found[(next + found.length) % found.length];
      return true;
    },
    /** @param {Category} category */
    toggleSignOff(category) {
      signedOff[category] = !signedOff[category];
      const name = category[0].toUpperCase() + category.slice(1);
      pushStep(`${signedOff[category] ? "sign off" : "un-sign off"} ${name}`, category);
    },
    /** @param {boolean} checked */
    setOutlinesAsWalls(checked) {
      settings.outlinesAsWalls = checked;
      clearSignOff("walls");
      pushStep("toggle object outlines as walls", "walls");
    },
    /** @param {number} rawValue */
    setFeetPerSquare(rawValue) {
      const before = settings.feetPerSquare;
      const feet = Math.round(rawValue);
      if (feet >= 1) settings.feetPerSquare = feet;
      const changed = settings.feetPerSquare !== before;
      if (changed) pushStep("change feet per square", "lights");
      return { value: settings.feetPerSquare, changed };
    },
    /** @param {boolean} checked */
    setBakedLighting(checked) {
      settings.bakedLighting = checked;
      pushStep("change baked lighting", "lights");
    },
    /** @param {string} hexColor */
    setAmbientLight(hexColor) {
      settings.ambientLight = `ff${hexColor.replace(/^#/, "")}`;
      pushStep("change ambient light", "lights");
    },
    /** @param {ExportTarget} target */
    setExportTarget(target) {
      settings.target = target;
      pushStep("change export target", null);
    },

    // --- Feature mutations ---
    /** @param {Portal} portal @param {boolean} closed */
    editPortalType(portal, closed) {
      portal.closed = closed;
      markPortalEdited(portal);
      clearSignOff("portals");
      syncInvariants();
      pushStep("edit portal", "portals");
    },
    /**
     * @param {Light} light
     * @param {{ rangeDisplay?: number, intensity?: number, color?: string, shadows?: boolean }} patch
     */
    editLight(light, patch) {
      let nextRange = light.range;
      let nextIntensity = light.intensity;
      let nextColor = light.color;
      let nextShadows = light.shadows;
      if (patch.rangeDisplay !== undefined) {
        if (!Number.isFinite(patch.rangeDisplay) || patch.rangeDisplay < 0) return false;
        nextRange = squaresFromDisplay(patch.rangeDisplay, settings);
      }
      if (patch.intensity !== undefined) {
        if (!Number.isFinite(patch.intensity)) return false;
        nextIntensity = patch.intensity;
      }
      if (patch.color !== undefined) {
        const color = normaliseColor(patch.color);
        if (!color) return false;
        nextColor = color;
      }
      if (patch.shadows !== undefined) nextShadows = patch.shadows;
      light.range = nextRange;
      light.intensity = nextIntensity;
      light.color = nextColor;
      light.shadows = nextShadows;
      clearSignOff("lights");
      syncInvariants();
      pushStep("edit light", "lights");
      return true;
    },
    /** @param {WallLayer} layer */
    switchWallLayer(layer) {
      if (!data || selection?.kind !== "wall" || selection.point >= 0 || selection.layer === layer) {
        return false;
      }
      const { wall } = selection;
      const previous = data[selection.layer];
      const index = previous.indexOf(wall);
      if (index < 0) {
        selection = null;
        return false;
      }
      previous.splice(index, 1);
      wall.source = EDITED;
      data[layer].push(wall);
      selection.layer = layer;
      clampSelectionToVisible();
      commitWallEdit(layer === "structural" ? "make wall structural" : "make object outline");
      return true;
    },
    deleteSelection,
    deleteSelectedPoint,
    finishWall() {
      const points = dedupe(drawing);
      drawing = [];
      if (data && points.length > 1) {
        const wall = { points, source: DRAWN };
        data.structural.push(wall);
        selection = { kind: "wall", layer: "structural", wall, point: -1 };
        clampSelectionToVisible();
        commitWallEdit("add wall");
        return true;
      }
      return false;
    },
    undoDrawingPoint() {
      if (drawing.length === 0) return false;
      drawing.pop();
      return true;
    },
    cancelActiveGesture() {
      if (drawing.length > 0) drawing = [];
      else if (portalStart) portalStart = null;
      else if (tool !== "select") setTool("select");
      else selection = null;
    },
    undo: () => travel("undo"),
    redo: () => travel("redo"),

    // --- Pointer gestures (zero DOM types) ---
    /** @param {{ x: number, y: number, clientX: number, clientY: number, scale: number }} input */
    pointerDown(input) {
      suppressPointerUp = false;
      downAt = { x: input.clientX, y: input.clientY };
      dragMoved = false;
      dragTarget = null;
      movedGluedEnd = false;
      dragRiders.clear();
      if (tool === "select") {
        const [top] = candidatesNear(input.x, input.y, input.scale);
        // Lines and empty ground pan; everything else is dragged.
        if (top && (top.kind !== "wall" || top.point >= 0)) dragTarget = top;
        gluedEnds = data && top?.kind === "portal" && top.end >= 0
          ? gluedEndsAt([...data.structural, ...data.outlines], top.portal.bounds[top.end])
          : [];
        if (top?.kind === "wall" && top.layer === "structural") {
          dragRiders.set(top.wall, portalsOn(top.wall));
        }
        if (top?.kind === "portal") {
          for (const wall of new Set(gluedEnds.map((end) => end.wall))) {
            dragRiders.set(wall, portalsOn(wall).filter((p) => p !== top.portal));
          }
        }
      }
      return { draggingFeature: dragTarget !== null };
    },
    /** @param {PointerInput} input */
    pointerMove(input) {
      if (suppressPointerUp) return { handled: true, moved: false };
      if (!dragTarget) return { handled: false, moved: false };
      if (!dragMoved && Math.hypot(input.clientX - downAt.x, input.clientY - downAt.y) <= DRAG_THRESHOLD_PX) {
        return { handled: true, moved: false };
      }
      dragMoved = true;
      const point = snappedPoint(input);
      const [gx, gy] = point;
      if (dragTarget.kind === "wall") {
        movePoint(dragTarget.wall, dragTarget.point, gx, gy);
        keepPortalsOn(dragTarget.wall, dragRiders.get(dragTarget.wall) ?? []);
      } else if (dragTarget.kind === "portal" && dragTarget.end >= 0) {
        const portal = dragTarget.portal;
        const radius = PICK_PX / input.scale / pixelsPerGrid;
        if (input.altKey) gluedEnds = [];
        const at = data && !gluedEnds.length
          ? endPoint(portal, dragTarget.end, data.structural, gx, gy, radius, input.altKey)
          : point;
        setPortalEnd(portal, dragTarget.end, at);
        for (const { wall, index } of gluedEnds) {
          if (wall.points[index][0] === at[0] && wall.points[index][1] === at[1]) continue;
          // Only the original end follows, even if a snap briefly closes the wall.
          wall.points[index] = [...at];
          wall.source = EDITED;
          movedGluedEnd = true;
        }
        if (gluedEnds.length) {
          for (const [wall, riders] of dragRiders) keepPortalsOn(wall, riders);
        }
      } else if (dragTarget.kind === "portal") {
        movePortal(dragTarget.portal, gx, gy);
      } else if (dragTarget.kind === "light") {
        dragTarget.light.position = [input.x / pixelsPerGrid, input.y / pixelsPerGrid];
      }
      return { handled: true, moved: true };
    },
    /** @param {PointerInput} input */
    pointerUp(input) {
      if (suppressPointerUp) {
        suppressPointerUp = false;
        return { changed: false, panned: false };
      }
      if (!data) {
        clearDrag();
        return { changed: false, panned: false };
      }
      if (commitActiveDrag()) return { changed: true, panned: false };
      if (Math.hypot(input.clientX - downAt.x, input.clientY - downAt.y) > DRAG_THRESHOLD_PX) {
        return { changed: false, panned: true };
      }
      if (tool === "portal") {
        const [gx, gy] = snappedPoint(input);
        const radius = snap ? ON_WALL : PICK_PX / input.scale / pixelsPerGrid;
        const hit = input.altKey ? null : nearestWall(data.structural, gx, gy, radius);
        if (!portalStart) {
          portalStart = { point: hit?.point ?? [gx, gy], wall: hit?.wall ?? null };
          return { changed: false, panned: false };
        }
        const slide = !input.altKey && portalStart.wall;
        const end = slide ? locate(slide, gx, gy).point : (hit?.point ?? [gx, gy]);
        if (Math.hypot(end[0] - portalStart.point[0], end[1] - portalStart.point[1]) < MIN_PORTAL) {
          return { changed: false, panned: false };
        }
        const portal = newPortal(portalStart.point, end);
        data.portals.push(portal);
        portalChanged(portal);
        selection = { kind: "portal", portal, end: -1 };
        setTool("select");
        syncInvariants();
        pushStep("add portal", "portals");
        return { changed: true, panned: false };
      }
      if (tool === "light") {
        const light = newLight(input.x / pixelsPerGrid, input.y / pixelsPerGrid);
        data.lights.push(light);
        clearSignOff("lights");
        selection = { kind: "light", light };
        setTool("select");
        syncInvariants();
        pushStep("add light", "lights");
        return { changed: true, panned: false };
      }
      if (tool === "wall") {
        drawing.push(snappedPoint(input));
        return { changed: false, panned: false };
      }
      if (tool === "split") {
        const [gx, gy] = toGrid(input.x, input.y);
        const wallTarget = selection?.kind === "wall" ? selection : null;
        const inRange = candidatesNear(input.x, input.y, input.scale)
          .some((hit) => hit.kind === "wall" && hit.wall === wallTarget?.wall);
        const pieces = wallTarget && inRange && splitWall(wallTarget.wall, gx, gy);
        const list = wallTarget?.layer === "structural" ? data.structural : data.outlines;
        const after = wallTarget?.layer === "structural" && pieces
          ? list.flatMap((w) => (w === wallTarget.wall ? pieces : [w]))
          : list;
        const splitsPortal = wallTarget?.layer === "structural" &&
          [...hosted].some((portal) => !hostOf(portal, after));
        if (wallTarget && pieces && !splitsPortal) {
          const index = list.indexOf(wallTarget.wall);
          if (index >= 0) {
            list.splice(index, 1, ...pieces);
            selection = { kind: "wall", layer: wallTarget.layer, wall: pieces[0], point: -1 };
            setTool("select");
            commitWallEdit("split wall");
            return { changed: true, panned: false };
          }
        }
        setTool("select");
        return { changed: false, panned: false };
      }
      selection = candidatesNear(input.x, input.y, input.scale)[0] ?? null;
      return { changed: false, panned: false };
    },
    /**
     * Recomputes hover snap target. Returns true if the display needs a redraw.
     * @param {{ x: number, y: number } | null} cursorAt
     * @param {number} scale
     * @param {boolean} altKey
     * @param {boolean} snapEnabled
     */
    refreshHoverSnap(cursorAt, scale, altKey, snapEnabled) {
      if (dragTarget) return false;
      const before = snap;
      snap = cursorAt ? computeSnap(cursorAt.x, cursorAt.y, scale, altKey, snapEnabled) : null;
      return tool === "wall" || before?.kind !== snap?.kind || before?.position !== snap?.position;
    },
    clearHoverSnap() {
      snap = null;
    },
  };
}
