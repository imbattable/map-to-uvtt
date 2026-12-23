// @ts-check
/// <reference lib="deno.ns" />

import { createOpenBattlemat } from "../../src/map_to_uvtt/static/open_battlemat.js";

function storage() {
  /** @type {Map<string, string>} */
  const items = new Map();
  return {
    getItem: (/** @type {string} */ key) => items.get(key) ?? null,
    setItem: (/** @type {string} */ key, /** @type {string} */ value) => items.set(key, value),
    removeItem: (/** @type {string} */ key) => items.delete(key),
  };
}

const a = new File([], "a.png");
const b = new File([], "b.png");
const grid = { ok: true, body: { width: 300, height: 200, size: 50, runnersUp: [] }, error: null };

function fixture(decode = async (/** @type {Blob} */ _file) => ({})) {
  /** @type {PromiseWithResolvers<typeof grid>} */
  const detection = Promise.withResolvers();
  const server = {
    launchBattlemat: () => Promise.resolve(/** @type {File | null} */ (null)),
    detectGrid: (/** @type {Blob} */ _file) => Promise.resolve(grid),
    detect: () => detection.promise,
    redetectWalls: () => detection.promise,
    exportUvtt: () => detection.promise,
  };
  const shared = storage();
  const local = storage();
  const held = new Set();
  const mat = createOpenBattlemat({
    server,
    decode,
    shared: () => shared,
    local: () => local,
    request: async (name, use) => {
      if (held.has(name)) return use(false);
      held.add(name);
      await use(true);
      held.delete(name);
    },
  });
  return { mat, detection, server };
}

Deno.test("a new battlemat drops pending detection and wall strategy replies", async () => {
  const { mat, detection } = fixture();
  await mat.open(a);
  const detected = mat.detect(50, null);
  const walls = mat.redetectWalls(50, "paired-edges");
  await mat.open(b);
  detection.resolve(grid);
  if (await detected || await walls) throw new Error("returned a reply for the previous battlemat");
});

Deno.test("a late launch image cannot replace a battlemat opened by the GM", async () => {
  const { mat, server } = fixture();
  /** @type {PromiseWithResolvers<File>} */
  const launch = Promise.withResolvers();
  server.launchBattlemat = () => launch.promise;
  const first = mat.open();
  await mat.open(b);
  launch.resolve(a);
  if (await first || mat.current()?.name !== "b.png") throw new Error("late launch won");
});

Deno.test("a late grid reply cannot replace a newer open or redirect its autosave", async () => {
  const { mat, server, detection } = fixture();
  server.detectGrid = (file) => file === a ? detection.promise : Promise.resolve(grid);
  const first = mat.open(a);
  await mat.open(b);
  detection.resolve(grid);
  if (await first || mat.current()?.name !== "b.png") throw new Error("older open won");
  mat.save({ walls: 1 });
  await mat.open(a);
  const restored = await mat.open(b);
  if (restored?.saved?.walls !== 1) throw new Error("wrong draft");
  mat.clear();
  if ((await mat.open(b))?.saved !== null) throw new Error("draft not cleared");
});

Deno.test("an unreadable image leaves the current detection running", async () => {
  const { mat, detection } = fixture(async (file) => {
    if (file === b) throw new Error("cannot decode");
    return {};
  });

  await mat.open(a);
  const pending = mat.detect(50, null);
  if (!(await mat.open(b))?.error) throw new Error("missing open error");
  detection.resolve(grid);
  if (!(await pending)?.ok || mat.current()?.name !== "a.png") throw new Error("lost detection");
});

Deno.test("a late export cannot replace the file for the selected target", async () => {
  const { mat, detection, server } = fixture();
  await mat.open(a);
  const first = mat.exportUvtt({ target: "smoke" });
  server.exportUvtt = async () => grid;
  const latest = await mat.exportUvtt({ target: "foundry" });
  detection.resolve(grid);
  if (!latest?.ok || await first) throw new Error("stale export accepted");
});
