// @ts-check

import { displayRange } from "./draft.js";
import { actionButton, checkboxField, inputField, numberField } from "./fields.js";

/** @typedef {import("./draft.js").Settings} Settings */
/** @typedef {import("./draft.js").Light} Light */

/**
 * Draws lights as flame markers with a faint ring at their range (grid squares).
 * @param {CanvasRenderingContext2D} ctx
 * @param {Light[]} lights
 * @param {Light | null} selected
 * @param {number} pixelsPerGrid
 * @param {number} scale
 */
export function drawLights(ctx, lights, selected, pixelsPerGrid, scale) {
  for (const light of lights) {
    const x = light.position[0] * pixelsPerGrid;
    const y = light.position[1] * pixelsPerGrid;
    const isSelected = light === selected;
    ctx.beginPath();
    ctx.arc(x, y, light.range * pixelsPerGrid, 0, Math.PI * 2);
    ctx.lineWidth = 1 / scale;
    ctx.strokeStyle = "rgba(255, 176, 80, 0.5)";
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x, y, 7 / scale, 0, Math.PI * 2);
    ctx.fillStyle = `#${light.color.slice(-6)}`;
    ctx.fill();
    ctx.lineWidth = (isSelected ? 3 : 1.5) / scale;
    ctx.strokeStyle = isSelected ? "#00e0ff" : "#000";
    ctx.stroke();
  }
}

/**
 * Fills the light popup. Edits apply on Enter or when a field loses focus; the draft keeps
 * range in squares while the popup shows the export target's unit.
 * @param {HTMLElement} form
 * @param {Light} light
 * @param {Settings} settings
 * @param {{
 *   onEdit: (patch: { rangeDisplay?: number, intensity?: number, color?: string, shadows?: boolean }) => boolean,
 *   onAfterEdit: () => void,
 *   onDelete: () => void,
 * }} handlers
 */
export function fillLightPopup(form, light, settings, handlers) {
  form.replaceChildren();
  /**
   * @param {string} id
   * @param {string} label
   * @param {number} value
   * @param {(value: number) => boolean} apply returns false to reject the value
   */
  const lightNumber = (id, label, value, apply) =>
    numberField(form, { id, label, value: String(value) }, apply, handlers.onAfterEdit);
  const range = displayRange(light.range, settings);
  lightNumber("light-range", range.label, range.value, (value) =>
    handlers.onEdit({ rangeDisplay: value })
  );
  lightNumber("light-intensity", "Intensity", light.intensity, (intensity) =>
    handlers.onEdit({ intensity })
  );
  const colorInput = inputField(
    form,
    { id: "light-color", label: "Colour", type: "text", value: light.color },
    (raw) => {
      if (!handlers.onEdit({ color: raw })) return false;
      colorInput.value = light.color;
      return true;
    },
    handlers.onAfterEdit,
  );
  checkboxField(
    form,
    { id: "light-shadows", label: "Shadows", checked: light.shadows },
    (checked) => {
      handlers.onEdit({ shadows: checked });
    },
    handlers.onAfterEdit,
  );
  actionButton(form, "Delete light", handlers.onDelete, "light-delete");
}