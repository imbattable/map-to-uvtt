// @ts-check

/** DOM lookup and popup form controls shared by editor panels. */

/**
 * The element with this id, checked to be of the expected type.
 * @template {HTMLElement} T
 * @param {string} id
 * @param {new () => T} type
 * @returns {T}
 */
export function el(id, type) {
  const found = document.getElementById(id);
  if (!(found instanceof type)) throw new Error(`#${id} missing`);
  return found;
}

/** @param {string} raw */
export const finite = (raw) => raw.trim() !== "" && Number.isFinite(Number(raw));

/**
 * @param {HTMLElement} panel
 * @param {string} label
 * @param {string} text
 * @returns {HTMLElement} the value cell
 */
export function textRow(panel, label, text) {
  const dt = document.createElement("dt");
  dt.textContent = label;
  const dd = document.createElement("dd");
  dd.textContent = text;
  panel.append(dt, dd);
  return dd;
}

/**
 * @param {HTMLElement} panel
 * @param {string} label
 * @param {() => void} onClick
 * @param {string} [id]
 */
export function actionButton(panel, label, onClick, id) {
  const button = document.createElement("button");
  button.type = "button";
  if (id) button.id = id;
  button.textContent = label;
  button.addEventListener("click", onClick);
  panel.append(button);
  return button;
}

/**
 * @template T
 * @param {HTMLElement} form
 * @param {T} current
 * @param {{value: T, label: string, id?: string}[]} choices
 * @param {(value: T) => void} select
 */
export function typeSwitch(form, current, choices, select) {
  const row = textRow(form, "Type", "");
  for (const { value, label, id } of choices) {
    const button = actionButton(row, label, () => {
      if (value !== current) select(value);
    }, id);
    button.setAttribute("aria-pressed", String(value === current));
  }
}

/**
 * @param {HTMLElement} panel
 * @param {string} label
 * @param {HTMLInputElement} input
 */
function inputRow(panel, label, input) {
  const dt = document.createElement("dt");
  dt.textContent = label;
  const dd = document.createElement("dd");
  dd.append(input);
  panel.append(dt, dd);
}

/**
 * A text or number field. The edit applies on Enter or when the field loses focus;
 * rejected input puts the last accepted value back.
 * @param {HTMLElement} panel
 * @param {{ id: string, label: string, type: "text" | "number", value: string }} spec
 * @param {(raw: string) => boolean} apply changes the item; returns false to reject the input
 * @param {() => void} onChange runs after an accepted edit
 * @returns {HTMLInputElement}
 */
export function inputField(panel, spec, apply, onChange) {
  const input = document.createElement("input");
  input.id = spec.id;
  input.type = spec.type;
  input.value = spec.value;
  if (spec.type === "number") input.step = "any";
  let accepted = spec.value;
  input.addEventListener("change", () => {
    if (apply(input.value)) {
      accepted = input.value;
      onChange();
    } else input.value = accepted;
  });
  inputRow(panel, spec.label, input);
  return input;
}

/**
 * A number field: non-numbers are rejected, and so is anything apply returns false for.
 * @param {HTMLElement} panel
 * @param {{ id: string, label: string, value: string }} spec
 * @param {(value: number) => boolean | void} apply changes the item; returns false to reject
 * @param {() => void} onChange runs after an accepted edit
 * @returns {HTMLInputElement}
 */
export function numberField(panel, spec, apply, onChange) {
  return inputField(
    panel,
    { ...spec, type: "number" },
    (raw) => finite(raw) && apply(Number(raw)) !== false,
    onChange,
  );
}

/**
 * A checkbox. The new state is applied before onChange records the edit.
 * @param {HTMLElement} panel
 * @param {{ id: string, label: string, checked: boolean }} spec
 * @param {(checked: boolean) => void} apply
 * @param {() => void} onChange
 * @returns {HTMLInputElement}
 */
export function checkboxField(panel, spec, apply, onChange) {
  const input = document.createElement("input");
  input.id = spec.id;
  input.type = "checkbox";
  input.checked = spec.checked;
  input.addEventListener("change", () => {
    apply(input.checked);
    onChange();
  });
  inputRow(panel, spec.label, input);
  return input;
}

/**
 * @param {HTMLElement} form
 * @param {import("./draft.js").WallLayer} layer
 * @param {number} pointCount
 * @param {(layer: import("./draft.js").WallLayer) => void} onSwitch
 * @param {() => void} onDelete
 */
export function fillWallPopup(form, layer, pointCount, onSwitch, onDelete) {
  form.replaceChildren();
  typeSwitch(form, layer, [
    { value: "structural", label: "Structural" },
    { value: "outlines", label: "Object outline" },
  ], onSwitch);
  textRow(form, "Points", String(pointCount));
  actionButton(form, "Delete", onDelete);
}
