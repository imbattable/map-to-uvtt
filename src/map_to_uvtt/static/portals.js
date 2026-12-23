// @ts-check

import { actionButton, textRow, typeSwitch } from "./fields.js";

/** @typedef {import("./draft.js").Portal} Portal */

export const DOOR_COLOR = "#00b050";
export const WINDOW_COLOR = "#b000ff";
export const SELECTED_COLOR = "#00e0ff";

/**
 * @param {CanvasRenderingContext2D} ctx
 * @param {Portal[]} portals
 * @param {Portal | null} selected
 * @param {number} selectedEnd the selected end of the selected portal, or -1
 * @param {number} pixelsPerGrid
 * @param {number} scale
 */
export function drawPortals(ctx, portals, selected, selectedEnd, pixelsPerGrid, scale) {
  for (const portal of portals) {
    const [[ax, ay], [bx, by]] = portal.bounds;
    ctx.beginPath();
    ctx.moveTo(ax * pixelsPerGrid, ay * pixelsPerGrid);
    ctx.lineTo(bx * pixelsPerGrid, by * pixelsPerGrid);
    ctx.lineCap = "round";
    ctx.lineWidth = (portal === selected ? 7 : 5) / scale;
    ctx.strokeStyle = portal === selected ? SELECTED_COLOR : portal.closed ? DOOR_COLOR : WINDOW_COLOR;
    ctx.stroke();
    ctx.lineCap = "butt";
  }
  if (!selected) return;
  selected.bounds.forEach(([x, y], end) => {
    ctx.beginPath();
    ctx.arc(x * pixelsPerGrid, y * pixelsPerGrid, 6 / scale, 0, Math.PI * 2);
    ctx.fillStyle = end === selectedEnd ? "#ff3030" : "#ffffff";
    ctx.fill();
    ctx.lineWidth = 2 / scale;
    ctx.strokeStyle = SELECTED_COLOR;
    ctx.stroke();
  });
}

/** @param {number} v */
const num = (v) => String(Math.round(v * 1000) / 1000);

/**
 * Fills the portal popup: door or window, its wall, and its width. Ends are edited by dragging.
 * @param {HTMLElement} form
 * @param {Portal} portal
 * @param {string} host
 * @param {{ onTypeChange: (closed: boolean) => void, onDelete: () => void }} handlers
 */
export function fillPortalPopup(form, portal, host, handlers) {
  form.replaceChildren();
  typeSwitch(form, portal.closed, [
    { value: true, label: "Door", id: "portal-door" },
    { value: false, label: "Window", id: "portal-window" },
  ], handlers.onTypeChange);
  textRow(form, "Sits", host).id = "portal-host";
  const [[ax, ay], [bx, by]] = portal.bounds;
  textRow(form, "Width (squares)", num(Math.hypot(bx - ax, by - ay))).id = "portal-width";
  actionButton(form, "Delete portal", handlers.onDelete, "portal-delete");
}
