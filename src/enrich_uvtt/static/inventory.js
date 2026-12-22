// @ts-check

import { sameTarget } from "./draft.js";

/** @typedef {import("./pick.js").Selection} Selection */
/** @typedef {import("./pick.js").Features} Features */

/**
 * @typedef {{
 *   onSelect: (target: Selection) => void,
 *   onHover: (target: Selection | null) => void,
 * }} InventoryHandlers
 */

/**
 * @param {Features} features
 * @returns {Record<string, { label: string, target: Selection }[]>}
 */
export function listFeatures(features) {
  return {
    structural: features.structural.map((wall, i) => ({
      label: `Wall ${i + 1}`,
      target: { kind: "wall", layer: "structural", wall, point: -1 },
    })),
    outlines: features.outlines.map((wall, i) => ({
      label: `Outline ${i + 1}`,
      target: { kind: "wall", layer: "outlines", wall, point: -1 },
    })),
    portals: features.portals.map((portal, i) => ({
      label: `${portal.closed ? "Door" : "Window"} ${i + 1}`,
      target: { kind: "portal", portal, end: -1 },
    })),
    lights: features.lights.map((light, i) => ({
      label: `Light ${i + 1}`,
      target: { kind: "light", light },
    })),
  };
}

/**
 * The inventory side panel: collapsible groups of every feature, in sync with the draft.
 * @param {HTMLElement} root
 * @param {InventoryHandlers} handlers
 */
export function setupInventory(root, handlers) {
  /** @type {Record<string, Selection[]>} */
  let targets = {};
  let shownKey = "";

  for (const button of root.querySelectorAll("button.collapse")) {
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", String(open));
      const group = /** @type {HTMLElement} */ (button.closest(".group"));
      for (const part of group.querySelectorAll(":scope > .items, :scope > .body")) {
        /** @type {HTMLElement} */ (part).hidden = !open;
      }
    });
  }

  /** @param {Event} event */
  function itemOf(event) {
    const li = /** @type {HTMLElement} */ (event.target).closest("li[data-index]");
    if (!(li instanceof HTMLElement)) return null;
    const group = /** @type {HTMLElement} */ (li.closest(".group")).dataset.group ?? "";
    return targets[group]?.[Number(li.dataset.index)] ?? null;
  }

  root.addEventListener("click", (event) => {
    const target = itemOf(event);
    if (target) handlers.onSelect(target);
  });
  root.addEventListener("mouseover", (event) => handlers.onHover(itemOf(event)));
  root.addEventListener("mouseleave", () => handlers.onHover(null));
  root.addEventListener("focusin", (event) => handlers.onHover(itemOf(event)));
  root.addEventListener("focusout", () => handlers.onHover(null));

  return {
    /**
     * @param {Features | null} features
     * @param {Selection | null} selection
     */
    render(features, selection) {
      const listed = listFeatures(
        features ?? { structural: [], outlines: [], portals: [], lights: [] },
      );
      targets = Object.fromEntries(
        Object.entries(listed).map(([group, items]) => [group, items.map((i) => i.target)]),
      );
      const key = JSON.stringify(
        Object.values(listed).map((items) => items.map((item) => item.label)),
      );
      if (key !== shownKey) {
        shownKey = key;
        for (const [group, items] of Object.entries(listed)) {
          const list = root.querySelector(`.group[data-group="${group}"] > .items`);
          if (!list) continue;
          list.replaceChildren(
            ...items.map((item, i) => {
              const li = document.createElement("li");
              li.dataset.index = String(i);
              const button = document.createElement("button");
              button.type = "button";
              button.textContent = item.label;
              li.append(button);
              return li;
            }),
          );
        }
      }
      for (const [group, list] of Object.entries(targets)) {
        const items = root.querySelectorAll(`.group[data-group="${group}"] > .items > li`);
        list.forEach((target, i) => {
          items[i]?.classList.toggle("selected", sameTarget(target, selection, true));
        });
      }
    },
  };
}
