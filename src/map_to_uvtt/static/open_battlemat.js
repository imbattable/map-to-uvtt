// @ts-check

import { draftKey, reserveDraft } from "./autosave.js";

/**
 * @template Image
 * @param {import("./autosave.js").StorageAdapters & {
 *   server: Pick<typeof import("./api.js"), "launchBattlemat" | "detectGrid" | "detect" | "redetectWalls" | "exportUvtt">,
 *   decode: (file: Blob) => Promise<Image>,
 * }} adapters
 */
export function createOpenBattlemat(adapters) {
  const { server } = adapters;
  /** @type {{file: File, name: string, image: Image, width: number, height: number, gridSizes: number[]} | null} */
  let current = null;
  /** @type {Awaited<ReturnType<typeof reserveDraft>> | null} */
  let draft = null;
  let started = 0;
  let newestReadable = 0;
  let switching = Promise.resolve();
  let exportId = 0;

  /** @param {File} [source] The GM's file, or the command-line battlemat if omitted. */
  async function open(source) {
    const id = ++started;
    const failed = { saved: null, error: "Could not open file." };
    const file = source ?? await server.launchBattlemat().catch(() => undefined);
    if (file === null || id < newestReadable) return null;
    if (!file) return failed;
    const reply = await server.detectGrid(file).catch(() => null);
    if (id < newestReadable) return null;
    if (!reply?.ok) return { saved: null, error: reply?.error ?? failed.error };
    const image = await adapters.decode(file).catch(() => null);
    if (id < newestReadable) return null;
    if (!image) return failed;
    newestReadable = id;
    const { width, height, size, runnersUp } = reply.body;
    const gridSizes = size === null ? [] : [size, ...runnersUp];
    const next = { file, name: file.name, image, width, height, gridSizes };
    const key = draftKey(next);
    // Serialize lock transfers, not image reads. A lock release is asynchronous.
    let released = Promise.resolve();
    const commit = switching.then(async () => {
      if (id !== newestReadable) return null;
      const reserved = draft?.key === key ? draft : await reserveDraft(key, adapters);
      if (id !== newestReadable) {
        await reserved.release();
        return null;
      }
      const previous = draft;
      draft = reserved;
      current = next;
      if (previous && previous !== draft) released = previous.release();
      return { saved: draft.load(), error: null };
    });
    switching = commit.then(() => released);
    return commit;
  }

  /** @param {(file: File) => ReturnType<typeof server.detect>} send */
  async function request(send) {
    const mat = current;
    if (!mat) return null;
    const reply = await send(mat.file).catch(() => ({ ok: false, body: null, error: null }));
    return mat === current ? reply : null;
  }

  return {
    open,
    current: () => current,
    save: (/** @type {object} */ state) => draft?.save(state),
    clear: () => draft?.clear(),
    /** @param {number} size @param {string | null} strategy */
    detect: (size, strategy) => request((file) => server.detect(file, size, strategy)),
    /** @param {number} size @param {string} strategy */
    redetectWalls: (size, strategy) => request((file) => server.redetectWalls(file, size, strategy)),
    /** @param {object} payload */
    async exportUvtt(payload) {
      const id = ++exportId;
      const reply = await request((file) => server.exportUvtt(file, payload));
      return id === exportId ? reply : null;
    },
  };
}
