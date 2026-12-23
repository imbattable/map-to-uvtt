// @ts-check

import { el } from "./fields.js";

/**
 * Wires the grid step: the pixels-per-grid field, the detected and runner-up sizes, and Confirm.
 * The choices move from the initial confirmation step into the editor's scale settings.
 * @param {{
 *   getBattlematSize: () => { width: number, height: number } | null,
 *   onPreview: (pixelsPerGrid: number) => void,
 *   onConfirm: (pixelsPerGrid: number) => void,
 * }} hooks onPreview gets 0 when the field holds no valid size
 */
export function setupGridStep(hooks) {
  const step = el("grid-step", HTMLElement);
  const controls = el("grid-controls", HTMLElement);
  const panel = el("panel-grid", HTMLElement);
  const reminder = el("grid-reminder", HTMLElement);
  const input = el("ppg", HTMLInputElement);
  const sizes = el("grid-sizes", HTMLElement);
  const warning = el("grid-warning", HTMLElement);
  const confirmButton = el("confirm", HTMLButtonElement);
  const stage = el("stage", HTMLElement);
  let size = 0;
  let confirmedSize = 0;
  let pendingInput = false;

  function update() {
    const value = Number(input.value);
    size = Number.isInteger(value) && value > 0 ? value : 0;
    const battlemat = hooks.getBattlematSize();
    const tiles =
      battlemat !== null && size > 0 && battlemat.width % size === 0 && battlemat.height % size === 0;
    warning.hidden = size === 0 || battlemat === null || tiles;
    for (const button of sizes.querySelectorAll("button")) {
      button.classList.toggle("selected", Number(button.dataset.size) === size);
    }
    confirmButton.disabled = size === 0;
    if (!confirmedSize) hooks.onPreview(size);
  }

  /** @param {number} value */
  function preview(value) {
    pendingInput = false;
    input.value = value > 0 ? String(value) : "";
    update();
  }

  function unconfirm() {
    confirmedSize = 0;
    step.insertBefore(controls, reminder);
    step.hidden = false;
    delete stage.dataset.gridConfirmed;
  }

  function submit() {
    if (size === 0 || size === confirmedSize) {
      if (confirmedSize) preview(confirmedSize);
      return;
    }
    if (confirmedSize && !confirm(
      "Changing the grid discards the draft, all your edits, and all sign-offs. Detection runs again on the new grid with the current wall strategy.",
    )) {
      preview(confirmedSize);
      return;
    }
    step.hidden = true;
    hooks.onConfirm(size);
  }

  /**
   * Opens the step unconfirmed, previewing the first size.
   * @param {number[]} detected the top size, then runner-ups
   */
  function show(detected) {
    sizes.replaceChildren();
    for (const value of detected) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = `${value} px`;
      button.dataset.size = String(value);
      button.addEventListener("pointerdown", (e) => {
        // A preset replaces the pending Other value; do not commit it by blurring first.
        if (confirmedSize && document.activeElement === input) e.preventDefault();
      });
      button.addEventListener("click", () => {
        preview(value);
        if (confirmedSize) submit();
      });
      sizes.append(button);
    }
    unconfirm();
    preview(detected[0] ?? 0);
  }

  /** @param {number} value */
  function setConfirmed(value) {
    confirmedSize = value;
    step.hidden = true;
    if (controls.parentElement !== panel) panel.append(controls);
    preview(value);
    stage.dataset.gridConfirmed = String(value);
    hooks.onPreview(value);
  }

  input.addEventListener("input", () => {
    pendingInput = true;
    update();
  });
  input.addEventListener("change", () => {
    if (confirmedSize && pendingInput) {
      pendingInput = false;
      submit();
    }
  });
  confirmButton.addEventListener("click", submit);

  return { show, setConfirmed, unconfirm };
}
