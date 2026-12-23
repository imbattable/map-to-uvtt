// @ts-check

import { el } from "./fields.js";

/**
 * Wires the Export button, the summary dialog, and the download.
 * @param {{
 *   draft: ReturnType<typeof import("./draft.js").createDraft>,
 *   exportUvtt: ReturnType<typeof import("./open_battlemat.js").createOpenBattlemat>["exportUvtt"],
 *   getName: () => string,
 *   onTargetChange: (target: "smoke" | "foundry") => void,
 * }} source
 */
export function setupExport(source) {
  const { draft } = source;
  const button = el("export", HTMLButtonElement);
  const dialog = el("export-dialog", HTMLDialogElement);
  const body = el("export-body", HTMLElement);
  const download = el("export-download", HTMLButtonElement);
  const cancel = el("export-cancel", HTMLButtonElement);
  const targetSelect = el("export-target", HTMLSelectElement);
  /** @type {any} */
  let pending = null;
  let pendingState = "";

  function refresh() {
    button.disabled = !draft.hasDraft() || !draft.isSignedOff();
  }

  /** @param {string} title @param {string[]} lines */
  function section(title, lines) {
    if (lines.length === 0) return;
    const heading = document.createElement("h3");
    heading.textContent = title;
    const list = document.createElement("ul");
    for (const line of lines) {
      const item = document.createElement("li");
      item.textContent = line;
      list.append(item);
    }
    body.append(heading, list);
  }

  async function build() {
    const payload = draft.exportPayload();
    if (!payload) return;
    const state = draft.snapshot();
    targetSelect.value = draft.settings().target;
    pending = null;
    download.disabled = true;
    body.replaceChildren();
    if (!dialog.open) dialog.showModal();
    const reply = await source.exportUvtt(payload);
    if (!reply || !dialog.open) return;
    const { ok, body: result, error } = reply;
    if (!ok) {
      section("Export blocked", [error ?? "Export failed."]);
      download.hidden = true;
    } else {
      pending = result.file;
      pendingState = state;
      const c = result.report.counts;
      section("Contents", [
        `Walls: ${c.walls}`,
        `Object outlines: ${c.object_outlines}`,
        `Doors: ${c.doors}`,
        `Windows: ${c.windows}`,
        `Lights: ${c.lights}`,
      ]);
      section("Warnings", result.report.warnings);
      section(
        "Fixes applied",
        result.report.fixes.map((/** @type {{ fix: string, count: number }} */ f) => `${f.fix} (${f.count})`),
      );
      section("Notes", result.report.notes);
      download.hidden = false;
      download.disabled = false;
    }
  }

  button.addEventListener("click", () => {
    if (!button.disabled) void build();
  });
  targetSelect.addEventListener("change", () => {
    source.onTargetChange(/** @type {"smoke" | "foundry"} */ (targetSelect.value));
    build();
  });

  download.addEventListener("click", () => {
    if (!pending) return;
    const stem = source.getName().replace(/\.[^.]+$/, "");
    const blob = new Blob([JSON.stringify(pending)], { type: "application/octet-stream" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `${stem}-${draft.settings().target}.uvtt`;
    link.click();
    draft.markExported(pendingState);
    URL.revokeObjectURL(link.href);
    dialog.close();
  });

  cancel.addEventListener("click", () => dialog.close());
  refresh();
  return { refresh, close: () => dialog.close(), isOpen: () => dialog.open };
}
