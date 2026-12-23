// @ts-check

/** @typedef {Pick<Storage, "getItem" | "setItem" | "removeItem">} Store */
/**
 * @typedef {{
 *   shared: () => Store,
 *   local: () => Store,
 *   request: (name: string, use: (available: boolean) => Promise<void>) => Promise<void>,
 * }} StorageAdapters
 */

/** @param {{ name: string, width: number, height: number }} battlemat */
export function draftKey(battlemat) {
  return `map-to-uvtt:draft:${battlemat.name}:${battlemat.width}x${battlemat.height}`;
}

/**
 * Only one tab can update the persistent copy. Other tabs keep their own
 * drafts across reloads, even if the first tab has since closed.
 * @param {string} key
 * @param {StorageAdapters} adapters
 */
export async function reserveDraft(key, adapters) {
  let store = adapters.local;
  let released = Promise.resolve();
  /** @type {() => void} */
  let release = () => {};
  try {
    if (store().getItem(key) === null) {
      const held = new Promise((resolve) => { release = () => resolve(undefined); });
      await new Promise((resolve, reject) => {
        released = adapters.request(key, async (available) => {
          if (available) store = adapters.shared;
          resolve(undefined);
          if (available) await held;
        }).catch(reject);
      });
    }
  } catch (error) {
    console.warn("Could not reserve the autosave. Using this tab only.", error);
  }
  return {
    key,
    release() {
      release();
      return released;
    },
    load() {
      try {
        const raw = store().getItem(key);
        return raw === null ? null : JSON.parse(raw);
      } catch {
        return null;
      }
    },
    save(/** @type {object} */ state) {
      try {
        store().setItem(key, JSON.stringify(state));
      } catch {
        // Storage full or unavailable: the GM keeps working, just without autosave.
      }
    },
    clear() {
      try {
        store().removeItem(key);
      } catch {
        // Nothing saved that we could remove.
      }
    },
  };
}
