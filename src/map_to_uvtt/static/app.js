// @ts-check

import * as server from "./api.js";
import { CATEGORIES, DRAWN, createDraft, visibleSection } from "./draft.js";
import { setupExport } from "./export.js";
import { el, fillWallPopup } from "./fields.js";
import { setupGridStep } from "./grid_step.js";
import { setupInventory } from "./inventory.js";
import { drawLights, fillLightPopup } from "./lights.js";
import { createOpenBattlemat } from "./open_battlemat.js";
import { drawPortals, fillPortalPopup } from "./portals.js";

/** @typedef {import("./draft.js").Wall} Wall */
/** @typedef {import("./draft.js").Selection} Selection */
/** @typedef {import("./draft.js").Tool} Tool */

const stage = el("stage", HTMLElement);
const canvas = el("canvas", HTMLCanvasElement);
const fileInput = el("file", HTMLInputElement);
const hint = el("hint", HTMLElement);
const status = el("status", HTMLElement);
const cursorReadout = el("cursor-readout", HTMLElement);
const spinner = el("spinner", HTMLDialogElement);
const review = el("review", HTMLElement);
const toolbar = el("toolbar", HTMLElement);
const popup = el("popup", HTMLElement);
const popupForm = el("popup-form", HTMLElement);
const snapToggle = el("snap-toggle", HTMLInputElement);
const toolHint = el("tool-hint", HTMLElement);
const strategyBox = el("strategy", HTMLElement);
const deletePointButton = el("tool-delete-point", HTMLButtonElement);
const outlinesAsWalls = el("outlines-as-walls", HTMLInputElement);
const discardButton = el("discard", HTMLButtonElement);
const undoButton = el("undo", HTMLButtonElement);
const redoButton = el("redo", HTMLButtonElement);
const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext("2d"));

const HANDLE_PX = 6;
const HOVER_COLOR = "#ffffff";

const mat = createOpenBattlemat({
  server,
  decode: decodeImage,
  shared: () => localStorage,
  local: () => sessionStorage,
  request: (name, use) => navigator.locks.request(name, { ifAvailable: true }, (lock) => use(!!lock)),
});
const view = { x: 0, y: 0, scale: 1 };
/** @type {Selection | null} */
let hovered = null;
/** @type {{ x: number, y: number } | null} */
let cursorAt = null;
/** @type {number | null} */
let activePointer = null;
let highlightTimer = 0;
let popupKey = "";

const draft = createDraft();

/**
 * The one-line hint for the next step of the current tool.
 * @param {{
 *   tool: Tool,
 *   selected: "wall" | "wall-point" | "portal" | "portal-end" | "light" | null,
 *   drawingPoints: number,
 *   portalEnds: number,
 * }} state
 */
function hintFor({ tool, selected, drawingPoints, portalEnds }) {
  if (tool === "wall") {
    return drawingPoints > 0
      ? "Click next point, double-click to finish, Backspace to undo point"
      : "Click to start a wall, Alt skips snapping, Esc to stop";
  }
  if (tool === "portal") {
    return portalEnds > 0
      ? "Click the second end along the same wall, Alt lets go of the wall, Esc to cancel"
      : "Click a wall to mark the first end of the portal, Alt lets go of the wall";
  }
  if (tool === "light") return "Click to place a light, Esc to stop";
  if (tool === "split") {
    return selected === "wall" || selected === "wall-point"
      ? "Click on the selected wall where it should split, Esc to cancel"
      : "Select a wall first, then click where it should split";
  }
  switch (selected) {
    case "wall-point":
      return "Drag to move the point, Delete to remove it, Esc to deselect";
    case "wall":
      return "Drag a point to move it, Delete removes the wall, Esc to deselect";
    case "portal-end":
      return "Drag the end and any joined wall ends, Alt moves it alone, Delete removes the portal";
    case "portal":
      return "Drag an end to resize, drag the middle to move, Delete removes the portal";
    case "light":
      return "Drag to move the light, Delete removes it, Esc to deselect";
    default:
      return "Click a feature to select it, Tab cycles what is under the cursor, drag to pan";
  }
}

const grid = setupGridStep({
  getBattlematSize: mat.current,
  onPreview: (size) => {
    draft.setPixelsPerGrid(size);
    canvas.dataset.grid = String(size);
    draw();
  },
  onConfirm: (size) => void runDetection(size),
});

const exporter = setupExport({
  draft,
  exportUvtt: mat.exportUvtt,
  getName: () => mat.current()?.name ?? "battlemat",
  onTargetChange: (target) => {
    draft.setExportTarget(target);
    saveNow();
    draw();
  },
});

const inventory = setupInventory(el("inventory", HTMLElement), {
  onSelect: (target) => {
    draft.selectFromInventory(target);
    syncLayerBoxes();
    syncToolButtons();
    syncSelection();
    panTo(target);
    draw();
  },
  onHover: (target) => {
    if (target === hovered) return;
    hovered = target;
    if (mat.current()) draw();
  },
});

const layerBoxes = {
  structural: el("show-structural", HTMLInputElement),
  outlines: el("show-outlines", HTMLInputElement),
  portals: el("show-portals", HTMLInputElement),
  lights: el("show-lights", HTMLInputElement),
};
const showWalls = el("show-walls", HTMLInputElement);

function saveNow() {
  const state = draft.toAutosave();
  if (state) mat.save(state);
}

function syncSettingInputs() {
  const values = draft.settings();
  el("feet-per-square", HTMLInputElement).value = String(values.feetPerSquare);
  el("baked-lighting", HTMLInputElement).checked = values.bakedLighting;
  el("ambient-light", HTMLInputElement).value = `#${values.ambientLight.slice(2)}`;
  outlinesAsWalls.checked = values.outlinesAsWalls;
}

function syncLayerBoxes() {
  const vis = draft.visible();
  layerBoxes.structural.checked = vis.structural;
  layerBoxes.outlines.checked = vis.outlines;
  layerBoxes.portals.checked = vis.portals;
  layerBoxes.lights.checked = vis.lights;
  showWalls.checked = vis.structural && vis.outlines;
  showWalls.indeterminate = vis.structural !== vis.outlines;
}

function syncSignoffs() {
  const signed = draft.signedOff();
  for (const category of CATEGORIES) {
    const isSigned = signed[category];
    const button = el(`signoff-${category}`, HTMLButtonElement);
    button.dataset.signed = String(isSigned);
    button.classList.toggle("signed", isSigned);
    button.textContent = isSigned ? "Undo sign-off" : `Sign off ${category}`;
  }
  exporter.refresh();
  saveNow();
}

function syncHistory() {
  const drawing = draft.drawing();
  const undoLabel = draft.undoLabel();
  const redoLabel = draft.redoLabel();
  undoButton.disabled = undoLabel === null || drawing.length > 0;
  redoButton.disabled = redoLabel === null || drawing.length > 0;
  undoButton.title = undoLabel === null ? "Nothing to undo" : `Undo: ${undoLabel}`;
  redoButton.title = redoLabel === null ? "Nothing to redo" : `Redo: ${redoLabel}`;
}

/** @param {Selection | null} target */
function describeSelection(target) {
  if (!target) return null;
  if (target.kind === "wall") return target.point >= 0 ? "wall-point" : "wall";
  if (target.kind === "portal") return target.end >= 0 ? "portal-end" : "portal";
  return "light";
}

function syncSelection() {
  const sel = draft.selection();
  const wall = sel?.kind === "wall" ? sel : null;
  const selected = describeSelection(sel) ?? "";
  canvas.dataset.selected = wall ? selected.replace("wall", wall.layer) : selected;
  deletePointButton.hidden = !wall || wall.point < 0;
}

function syncToolButtons() {
  const current = draft.tool();
  canvas.dataset.tool = current;
  for (const button of toolbar.querySelectorAll("button[data-tool]")) {
    button.classList.toggle("active", /** @type {HTMLElement} */ (button).dataset.tool === current);
  }
  canvas.style.cursor = current === "select" ? "" : "crosshair";
}

function syncDraftChrome() {
  const data = draft.data();
  if (!data) return;
  canvas.dataset.draft = `${data.structural.length}/${data.outlines.length}`;
  canvas.dataset.portals = String(data.portals.length);
  canvas.dataset.lights = String(data.lights.length);
  el("lights-count", HTMLElement).textContent = `${data.lights.length} light(s) detected.`;
  for (const name of ["floor-boundary", "paired-edges"]) {
    const label = el(`strategy-${name}`, HTMLElement);
    const input = /** @type {HTMLInputElement} */ (label.querySelector("input"));
    input.checked = data.strategyUsed === name;
    const mark = /** @type {HTMLElement} */ (label.querySelector("em"));
    mark.hidden = data.autoStrategy !== name;
  }
  discardButton.hidden = false;
}

function refreshAll() {
  syncSelection();
  syncToolButtons();
  syncSignoffs();
  syncDraftChrome();
  draw();
}

/** @param {boolean} shown */
function showEditor(shown) {
  review.hidden = !shown;
  toolbar.hidden = !shown;
}

/** @param {string} category */
function highlight(category) {
  review.dataset.highlight = category;
  clearTimeout(highlightTimer);
  highlightTimer = window.setTimeout(() => delete review.dataset.highlight, 1200);
}

/** @param {"undo" | "redo"} direction */
function travel(direction) {
  const result = direction === "undo" ? draft.undo() : draft.redo();
  if (!result) return;
  grid.setConfirmed(draft.pixelsPerGrid());
  syncSettingInputs();
  if (result.category) highlight(result.category);
  refreshAll();
}

/** @param {Wall} wall @param {string} color @param {number} lineWidth */
function strokeWall(wall, color, lineWidth) {
  const ppg = draft.pixelsPerGrid();
  ctx.beginPath();
  wall.points.forEach(([x, y], i) => {
    const px = x * ppg;
    const py = y * ppg;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.lineWidth = lineWidth / view.scale;
  ctx.strokeStyle = color;
  ctx.stroke();
}

function drawWalls() {
  const data = draft.data();
  if (!data) return;
  const ppg = draft.pixelsPerGrid();
  const vis = draft.visible();
  const sel = draft.selection();
  const drawing = draft.drawing();
  const snap = draft.snap();
  const portalStart = draft.portalStart();

  if (vis.structural) {
    for (const w of draft.cutWalls()) strokeWall(w, "#0050ff", 3);
  }
  if (vis.outlines) {
    for (const w of data.outlines) strokeWall(w, "#ff9a00", 3);
  }
  const picked = sel?.kind === "wall" ? sel : null;
  if (picked) {
    for (const piece of draft.wallPieces(picked)) strokeWall(piece, "#00e0ff", 5);
    picked.wall.points.forEach(([x, y], i) => {
      ctx.beginPath();
      ctx.arc(x * ppg, y * ppg, HANDLE_PX / view.scale, 0, Math.PI * 2);
      ctx.fillStyle = i === picked.point ? "#ff3030" : "#ffffff";
      ctx.fill();
      ctx.lineWidth = 2 / view.scale;
      ctx.strokeStyle = "#00e0ff";
      ctx.stroke();
    });
  }
  if (drawing.length > 0) strokeWall({ points: drawing, source: DRAWN }, "#ff00ff", 3);
  const preview = draft.previewWallSegment(cursorAt);
  if (preview) strokeWall({ points: preview, source: DRAWN }, "#ffa0ff", 2);
  if (snap) {
    const [x, y] = [snap.position[0] * ppg, snap.position[1] * ppg];
    const size = 9 / view.scale;
    ctx.lineWidth = 2.5 / view.scale;
    ctx.strokeStyle = "#ffee00";
    if (snap.kind === "point") {
      ctx.beginPath();
      ctx.arc(x, y, size, 0, Math.PI * 2);
      ctx.stroke();
    } else ctx.strokeRect(x - size / 2, y - size / 2, size, size);
  }
  const portal = sel?.kind === "portal" ? sel : null;
  if (vis.portals) {
    drawPortals(ctx, data.portals, portal?.portal ?? null, portal?.end ?? -1, ppg, view.scale);
  }
  if (portalStart) {
    ctx.beginPath();
    ctx.arc(portalStart.point[0] * ppg, portalStart.point[1] * ppg, 6 / view.scale, 0, Math.PI * 2);
    ctx.fillStyle = "#ff3030";
    ctx.fill();
  }
}

function drawHover() {
  if (!hovered) return;
  const ppg = draft.pixelsPerGrid();
  ctx.strokeStyle = HOVER_COLOR;
  ctx.fillStyle = HOVER_COLOR;
  if (hovered.kind === "wall") {
    strokeWall(hovered.wall, HOVER_COLOR, 7);
  } else if (hovered.kind === "portal") {
    const [[ax, ay], [bx, by]] = hovered.portal.bounds;
    ctx.beginPath();
    ctx.moveTo(ax * ppg, ay * ppg);
    ctx.lineTo(bx * ppg, by * ppg);
    ctx.lineCap = "round";
    ctx.lineWidth = 9 / view.scale;
    ctx.stroke();
    ctx.lineCap = "butt";
  } else {
    const [x, y] = hovered.light.position;
    ctx.beginPath();
    ctx.arc(x * ppg, y * ppg, 14 / view.scale, 0, Math.PI * 2);
    ctx.lineWidth = 4 / view.scale;
    ctx.stroke();
  }
}

/** @param {Selection} target */
function featureBounds(target) {
  const points = target.kind === "light"
    ? [target.light.position]
    : target.kind === "portal"
    ? target.portal.bounds
    : target.wall.points;
  let left = Infinity, right = -Infinity, top = Infinity, bottom = -Infinity;
  for (const [x, y] of points) {
    left = Math.min(left, x);
    right = Math.max(right, x);
    top = Math.min(top, y);
    bottom = Math.max(bottom, y);
  }
  return { left, right, top, bottom };
}

/** @param {Selection} target */
function panTo(target) {
  const bounds = featureBounds(target);
  const section = target.kind === "wall" ? visibleSection(draft.wallPieces(target), bounds) : null;
  const scale = draft.pixelsPerGrid() * view.scale;
  const { left, right } = section ?? bounds;
  view.x = (canvas.clientWidth + (section ? review.offsetWidth : 0)) / 2 - (left + right) / 2 * scale;
  view.y = canvas.clientHeight / 2 - (section?.y ?? (bounds.top + bounds.bottom) / 2) * scale;
}

function popupAnchor() {
  const sel = draft.selection();
  if (!sel || !draft.hasDraft()) return null;
  const scale = draft.pixelsPerGrid() * view.scale;
  if (sel.kind === "wall") {
    if (sel.point >= 0) return null;
    const section = visibleSection(draft.wallPieces(sel), {
      left: (review.offsetWidth - view.x) / scale,
      right: (stage.clientWidth - view.x) / scale,
      top: -view.y / scale,
      bottom: (stage.clientHeight - view.y) / scale,
    });
    return section && {
      left: view.x + section.left * scale,
      right: view.x + section.right * scale,
      y: view.y + section.y * scale,
      gap: 18,
    };
  }
  const bounds = featureBounds(sel);
  const left = view.x + bounds.left * scale;
  const right = view.x + bounds.right * scale;
  const top = Math.max(0, view.y + bounds.top * scale);
  const bottom = Math.min(stage.clientHeight, view.y + bounds.bottom * scale);
  if (right < 0 || left > stage.clientWidth || top > bottom) return null;
  return { left, right, y: (top + bottom) / 2, gap: sel.kind === "light" ? 12 : 18 };
}

function renderPopup() {
  const sel = draft.selection();
  const anchor = popupAnchor();
  const gesture = draft.drawing().length > 0 || draft.isDraggingFeature() || draft.tool() !== "select";
  const width = stage.clientWidth;
  const height = stage.clientHeight;
  if (!draft.hasDraft() || !sel || !anchor || gesture) {
    popup.hidden = true;
    return;
  }
  const settings = draft.settings();
  const pointCount = sel.kind === "wall" ? draft.pointCount(sel.wall) : 0;
  /** @param {import("./draft.js").Light} light */
  const lightKey = (light) => JSON.stringify([light, settings.target, settings.feetPerSquare]);
  const key = sel.kind === "wall"
    ? `wall:${sel.layer}:${pointCount}`
    : sel.kind === "light"
    ? lightKey(sel.light)
    : JSON.stringify([sel.portal, draft.portalHost(sel.portal)]);
  if (key !== popupKey || popup.hidden) {
    popupKey = key;
    if (sel.kind === "wall") {
      fillWallPopup(
        popupForm,
        sel.layer,
        pointCount,
        (layer) => {
          if (draft.switchWallLayer(layer)) refreshAll();
        },
        () => {
          if (draft.deleteSelection()) refreshAll();
        },
      );
    } else if (sel.kind === "light") {
      const light = sel.light;
      fillLightPopup(popupForm, light, settings, {
        onEdit: (patch) => draft.editLight(light, patch),
        onAfterEdit: () => {
          // The form already shows this edit. Keep its fields for the next focus event.
          popupKey = lightKey(light);
          refreshAll();
        },
        onDelete: () => {
          if (draft.deleteSelection()) refreshAll();
        },
      });
    } else {
      const portal = sel.portal;
      fillPortalPopup(popupForm, portal, draft.portalHost(portal), {
        onTypeChange: (closed) => {
          draft.editPortalType(portal, closed);
          refreshAll();
        },
        onDelete: () => {
          if (draft.deleteSelection()) refreshAll();
        },
      });
    }
  }
  popup.hidden = false;
  const margin = 4;
  const minLeft = review.offsetWidth + margin;
  const maxLeft = width - popup.offsetWidth - margin;
  let left = anchor.right + anchor.gap;
  let top = anchor.y - popup.offsetHeight / 2;
  if (left > maxLeft) left = anchor.left - anchor.gap - popup.offsetWidth;
  if (left < minLeft) {
    left = (anchor.left + anchor.right - popup.offsetWidth) / 2;
    top = anchor.y + anchor.gap;
    if (top + popup.offsetHeight > height - margin) top = anchor.y - anchor.gap - popup.offsetHeight;
  }
  popup.style.left = `${Math.max(minLeft, Math.min(left, maxLeft))}px`;
  popup.style.top = `${Math.max(margin, Math.min(top, height - popup.offsetHeight - margin))}px`;
}

function draw() {
  const data = draft.data();
  const sel = draft.selection();
  const drawing = draft.drawing();
  const snap = draft.snap();
  const ppg = draft.pixelsPerGrid();
  canvas.dataset.drawing = String(drawing.length);
  canvas.dataset.snap = snap?.kind ?? "";
  toolHint.hidden = !data;
  toolHint.textContent = hintFor({
    tool: draft.tool(),
    selected: describeSelection(sel),
    drawingPoints: drawing.length,
    portalEnds: draft.portalStart() ? 1 : 0,
  });
  syncHistory();
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const battlemat = mat.current();
  if (!battlemat) return;
  ctx.setTransform(dpr * view.scale, 0, 0, dpr * view.scale, dpr * view.x, dpr * view.y);
  ctx.drawImage(battlemat.image, 0, 0);
  if (ppg > 0) {
    ctx.beginPath();
    for (let x = 0; x <= battlemat.width; x += ppg) {
      ctx.moveTo(x, 0);
      ctx.lineTo(x, battlemat.height);
    }
    for (let y = 0; y <= battlemat.height; y += ppg) {
      ctx.moveTo(0, y);
      ctx.lineTo(battlemat.width, y);
    }
    ctx.lineWidth = 1 / view.scale;
    ctx.strokeStyle = "rgba(255, 0, 0, 0.8)";
    ctx.stroke();
  }
  drawWalls();
  if (data && draft.visible().lights) {
    const light = sel?.kind === "light" ? sel.light : null;
    drawLights(ctx, data.lights, light, ppg, view.scale);
  }
  drawHover();
  inventory.render(data, sel);
  renderPopup();
}

function fit() {
  const battlemat = mat.current();
  if (!battlemat) return;
  view.scale = Math.min(canvas.clientWidth / battlemat.width, canvas.clientHeight / battlemat.height, 1);
  view.x = (canvas.clientWidth - battlemat.width * view.scale) / 2;
  view.y = (canvas.clientHeight - battlemat.height * view.scale) / 2;
}

function resetViewDraft(keepHistory = false) {
  draft.reset(keepHistory);
  popup.hidden = true;
  outlinesAsWalls.checked = false;
  showEditor(false);
  discardButton.hidden = true;
  syncSelection();
  syncToolButtons();
  syncSignoffs();
  syncHistory();
}

/** @param {Blob} file */
async function decodeImage(file) {
  const image = new Image();
  const url = URL.createObjectURL(file);
  image.src = url;
  try {
    await image.decode();
    return image;
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** @param {File} [file] */
async function openBattlemat(file) {
  const result = await mat.open(file);
  if (!result) return;
  if (result.error) {
    status.textContent = result.error;
    return;
  }
  const battlemat = mat.current();
  if (!battlemat) return;
  const { name, width, height } = battlemat;
  spinner.close();
  exporter.close();
  stage.dataset.battlemat = name;
  status.textContent = `${name} (${width}×${height})`;
  hint.hidden = true;
  resetViewDraft();
  draft.resetSettings();
  syncSettingInputs();
  fit();
  grid.show(battlemat.gridSizes);
  if (draft.loadSaved(result.saved)) {
    grid.setConfirmed(draft.pixelsPerGrid());
    syncSettingInputs();
    showEditor(true);
    refreshAll();
  }
}

/** @param {number} size */
async function runDetection(size) {
  const previous = draft.data();
  spinner.showModal();
  const reply = await mat.detect(size, previous?.strategyUsed ?? null);
  if (!reply) return;
  try {
    const { ok, body: result, error } = reply;
    if (!ok) {
      status.textContent = error ?? "Detection failed.";
      if (previous) grid.setConfirmed(draft.pixelsPerGrid());
      else grid.unconfirm();
      return;
    }
    draft.loadDetected(size, result);
    grid.setConfirmed(size);
    syncSettingInputs();
    showEditor(true);
    refreshAll();
  } finally {
    spinner.close();
  }
}

/** @param {string} strategy */
async function switchStrategy(strategy) {
  const data = draft.data();
  if (!data || strategy === data.strategyUsed) return;
  const lost = draft.gmLossSummary();
  if (lost.length > 0) {
    const ok = confirm(
      `Switching wall strategy replaces all walls, object outlines, and portals. You will lose:\n${lost.join("\n")}`,
    );
    if (!ok) {
      syncDraftChrome();
      return;
    }
  }
  spinner.showModal();
  const reply = await mat.redetectWalls(draft.pixelsPerGrid(), strategy);
  if (!reply) return;
  try {
    const { ok, body: result, error } = reply;
    if (!ok) {
      status.textContent = error ?? "Wall detection failed.";
      syncDraftChrome();
      return;
    }
    draft.replaceWalls(result);
    refreshAll();
  } finally {
    spinner.close();
  }
}

/** @param {PointerEvent | MouseEvent} e */
function imagePoint(e) {
  const rect = canvas.getBoundingClientRect();
  return {
    x: (e.clientX - rect.left - view.x) / view.scale,
    y: (e.clientY - rect.top - view.y) / view.scale,
  };
}

/** @param {PointerEvent} e */
function pointerInput(e) {
  const { x, y } = imagePoint(e);
  return {
    x,
    y,
    clientX: e.clientX,
    clientY: e.clientY,
    scale: view.scale,
    altKey: e.altKey,
    snapEnabled: snapToggle.checked,
  };
}

/** @param {boolean} altKey */
function refreshSnap(altKey) {
  if (draft.refreshHoverSnap(cursorAt, view.scale, altKey, snapToggle.checked)) draw();
}

/** @param {PointerEvent} e */
function showCursorReadout(e) {
  const battlemat = mat.current();
  const { x, y } = imagePoint(e);
  const draggedOffCanvas = canvas.hasPointerCapture(e.pointerId) &&
    document.elementFromPoint(e.clientX, e.clientY) !== canvas;
  if (draggedOffCanvas || !battlemat || x < 0 || y < 0 || x >= battlemat.width || y >= battlemat.height) {
    cursorReadout.textContent = "–";
    return;
  }
  const ppg = draft.pixelsPerGrid();
  const cell = ppg > 0 ? ` · cell ${Math.floor(x / ppg)},${Math.floor(y / ppg)}` : "";
  cursorReadout.textContent = `x ${Math.floor(x)}, y ${Math.floor(y)}${cell}`;
}

// --- Event wiring ---
window.addEventListener("beforeunload", (event) => {
  if (draft.isDirty()) {
    event.preventDefault();
    event.returnValue = true;
  }
});

undoButton.addEventListener("click", () => travel("undo"));
redoButton.addEventListener("click", () => travel("redo"));

for (const category of CATEGORIES) {
  el(`signoff-${category}`, HTMLButtonElement).addEventListener("click", () => {
    draft.toggleSignOff(category);
    syncSignoffs();
    syncHistory();
  });
}

outlinesAsWalls.addEventListener("change", () => {
  draft.setOutlinesAsWalls(outlinesAsWalls.checked);
  syncSignoffs();
  syncHistory();
});

el("feet-per-square", HTMLInputElement).addEventListener("change", (event) => {
  const input = /** @type {HTMLInputElement} */ (event.target);
  const { value } = draft.setFeetPerSquare(Number(input.value));
  input.value = String(value);
  saveNow();
  draw();
});

el("baked-lighting", HTMLInputElement).addEventListener("change", (event) => {
  draft.setBakedLighting(/** @type {HTMLInputElement} */ (event.target).checked);
  saveNow();
  syncHistory();
});

el("ambient-light", HTMLInputElement).addEventListener("change", (event) => {
  draft.setAmbientLight(/** @type {HTMLInputElement} */ (event.target).value);
  saveNow();
  syncHistory();
});

for (const [layer, box] of Object.entries(layerBoxes)) {
  box.addEventListener("change", () => {
    draft.setVisible(/** @type {keyof typeof layerBoxes} */ (layer), box.checked);
    syncLayerBoxes();
    syncSelection();
    draw();
  });
}

showWalls.addEventListener("change", () => {
  const shown = showWalls.checked;
  draft.setVisible("structural", shown);
  draft.setVisible("outlines", shown);
  syncLayerBoxes();
  syncSelection();
  draw();
});

popup.addEventListener("keydown", (e) => {
  e.stopPropagation();
  if (e.key === "Escape") {
    draft.select(null);
    syncSelection();
    draw();
  }
});

el("popup-close", HTMLButtonElement).addEventListener("click", () => {
  draft.select(null);
  syncSelection();
  draw();
});

discardButton.addEventListener("click", () => {
  if (!draft.hasDraft()) return;
  if (!confirm("Discard the draft, all edits, and all sign-offs, and start over?")) return;
  draft.resetSettings();
  syncSettingInputs();
  mat.clear();
  resetViewDraft();
  delete canvas.dataset.draft;
  grid.show(mat.current()?.gridSizes ?? []);
});

fileInput.addEventListener("change", () => {
  const file = fileInput.files?.[0];
  fileInput.value = "";
  if (file) void openBattlemat(file);
});

stage.addEventListener("dragover", (e) => {
  e.preventDefault();
  stage.classList.add("dragover");
});
stage.addEventListener("dragleave", () => stage.classList.remove("dragover"));
stage.addEventListener("drop", (e) => {
  e.preventDefault();
  stage.classList.remove("dragover");
  const file = e.dataTransfer?.files[0];
  if (file) void openBattlemat(file);
});

for (const input of strategyBox.querySelectorAll("input")) {
  input.addEventListener("change", () => void switchStrategy(input.value));
}

/** @param {Tool} next */
function switchTool(next) {
  if (draft.setTool(next)) {
    refreshAll();
    return;
  }
  syncSelection();
  syncToolButtons();
  draw();
}

function finishWall() {
  if (draft.finishWall()) refreshAll();
  else draw();
}

for (const button of toolbar.querySelectorAll("button[data-tool]")) {
  button.addEventListener("click", () => {
    const next = /** @type {Tool} */ (/** @type {HTMLElement} */ (button).dataset.tool);
    switchTool(next === draft.tool() && next !== "select" ? "select" : next);
  });
}

el("tool-delete", HTMLElement).addEventListener("click", () => {
  if (draft.deleteSelection()) refreshAll();
});

deletePointButton.addEventListener("click", () => {
  if (draft.deleteSelectedPoint()) refreshAll();
});

/** @type {Record<string, Tool>} */
const TOOL_KEYS = { v: "select", w: "wall", p: "portal", l: "light" };

window.addEventListener("keydown", (e) => {
  if (spinner.open || exporter.isOpen()) return;
  const target = e.target;
  if (target instanceof HTMLInputElement && ["text", "number"].includes(target.type)) return;
  const key = e.key.toLowerCase();
  const modified = e.ctrlKey || e.metaKey;
  const undoKey = modified && key === "z" && !e.shiftKey;
  const redoKey = modified && (key === "y" || (key === "z" && e.shiftKey));
  if (draft.drawing().length > 0 && (e.key === "Backspace" || undoKey || redoKey)) {
    e.preventDefault();
    if (!redoKey && draft.undoDrawingPoint()) draw();
    return;
  }
  if (undoKey || redoKey) {
    e.preventDefault();
    travel(redoKey ? "redo" : "undo");
    return;
  }
  if (modified || e.altKey || !draft.hasDraft()) return;
  if (e.key === "Tab") {
    if (draft.tool() === "select" && cursorAt) {
      e.preventDefault();
      if (draft.cycleSelection(cursorAt.x, cursorAt.y, view.scale, e.shiftKey ? -1 : 1)) {
        syncSelection();
        draw();
      }
    }
  } else if (e.key === "Enter" && draft.tool() === "wall") {
    finishWall();
  } else if (e.key === "Escape") {
    draft.cancelActiveGesture();
    syncSelection();
    syncToolButtons();
    draw();
  } else if ((e.key === "Delete" || e.key === "Backspace") && draft.tool() === "select") {
    const sel = draft.selection();
    const removed = sel?.kind === "wall" && sel.point >= 0
      ? draft.deleteSelectedPoint()
      : draft.deleteSelection();
    if (removed) refreshAll();
  } else if (TOOL_KEYS[key] && !e.shiftKey && draft.tool() !== TOOL_KEYS[key]) {
    switchTool(TOOL_KEYS[key]);
  }
});

canvas.addEventListener("dblclick", () => {
  if (draft.tool() === "wall") finishWall();
});

canvas.addEventListener("pointerdown", (e) => {
  if (e.button !== 0 || !e.isPrimary || activePointer !== null) return;
  canvas.setPointerCapture(e.pointerId);
  const { x, y } = imagePoint(e);
  draft.pointerDown({ x, y, clientX: e.clientX, clientY: e.clientY, scale: view.scale });
  activePointer = e.pointerId;
});

canvas.addEventListener("pointermove", (e) => {
  if (!e.isPrimary || (activePointer !== null && e.pointerId !== activePointer)) return;
  cursorAt = imagePoint(e);
  if (activePointer === null) return;
  if (!(e.buttons & 1)) {
    endPress(e);
    return;
  }
  const move = draft.pointerMove(pointerInput(e));
  if (move.handled) {
    if (move.moved) draw();
    return;
  }
  view.x += e.movementX;
  view.y += e.movementY;
  draw();
});
canvas.addEventListener("pointermove", showCursorReadout);
canvas.addEventListener("pointermove", (e) => refreshSnap(e.altKey));

/** @param {PointerEvent} e */
function endPress(e) {
  if (e.pointerId !== activePointer) return;
  activePointer = null;
  if (e.type !== "pointerup" || e.button !== 0) {
    if (draft.finishDrag()) refreshAll();
    return;
  }
  const result = draft.pointerUp(pointerInput(e));
  if (result.changed) {
    refreshAll();
  } else {
    syncSelection();
    syncToolButtons();
    draw();
  }
}
canvas.addEventListener("pointerup", endPress);
canvas.addEventListener("pointercancel", endPress);
canvas.addEventListener("lostpointercapture", endPress);

canvas.addEventListener("pointerleave", () => {
  cursorReadout.textContent = "–";
  cursorAt = null;
  draft.clearHoverSnap();
  draw();
});

snapToggle.addEventListener("change", () => refreshSnap(false));
window.addEventListener("keydown", (e) => e.key === "Alt" && refreshSnap(true));
window.addEventListener("keyup", (e) => e.key === "Alt" && refreshSnap(false));

canvas.addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    const factor = Math.exp(-e.deltaY * 0.0015);
    const scale = Math.min(Math.max(view.scale * factor, 0.02), 50);
    const k = scale / view.scale;
    view.x = px - (px - view.x) * k;
    view.y = py - (py - view.y) * k;
    view.scale = scale;
    canvas.dataset.zoom = scale.toFixed(4);
    draw();
  },
  { passive: false },
);
window.addEventListener("resize", draw);

function connectTab() {
  const socket = new WebSocket(`ws://${location.host}/api/tab${location.search}`);
  socket.onclose = () => window.setTimeout(connectTab, 1000);
  window.addEventListener("pagehide", () => {
    socket.onclose = null;
    socket.close();
  }, { once: true });
}
connectTab();
const instance = await (await fetch("/api/instance")).json();
el("version", HTMLElement).textContent = instance.version;
window.addEventListener("pageshow", (event) => {
  if (event.persisted) connectTab();
});

await openBattlemat();
