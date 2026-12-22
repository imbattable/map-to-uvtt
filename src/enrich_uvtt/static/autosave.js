// @ts-check

/** The autosaved draft is keyed by battlemat: file name plus pixel size. */
/** @param {{ name: string, width: number, height: number }} battlemat */
function key(battlemat) {
  return `enrich-uvtt:draft:${battlemat.name}:${battlemat.width}x${battlemat.height}`;
}

let privateDraft = false;
/** @type {(() => void) | undefined} */
let release;

/**
 * Only one tab can update the persistent copy. Other tabs keep their own
 * drafts across reloads, even if the first tab has since closed.
 * @param {{ name: string, width: number, height: number }} battlemat
 */
export async function selectDraft(battlemat) {
  release?.();
  const name = key(battlemat);
  const held = new Promise((resolve) => { release = () => resolve(undefined); });
  try {
    privateDraft = sessionStorage.getItem(name) !== null;
    if (privateDraft) return;
    await new Promise((resolve, reject) => {
      navigator.locks.request(name, { ifAvailable: true }, (lock) => {
        privateDraft = !lock;
        resolve(undefined);
        if (lock) return held;
      }).catch(reject);
    });
  } catch (error) {
    console.warn("Could not reserve the autosave. Using this tab only.", error);
    privateDraft = true;
  }
}

/**
 * @param {{ name: string, width: number, height: number }} battlemat
 * @param {object} state
 */
export function saveDraft(battlemat, state) {
  try {
    (privateDraft ? sessionStorage : localStorage).setItem(key(battlemat), JSON.stringify(state));
  } catch {
    // Storage full or unavailable: the GM keeps working, just without autosave.
  }
}

/** @param {{ name: string, width: number, height: number }} battlemat */
export function loadDraft(battlemat) {
  try {
    const raw = (privateDraft ? sessionStorage : localStorage).getItem(key(battlemat));
    return raw === null ? null : JSON.parse(raw);
  } catch {
    return null;
  }
}

/** @param {{ name: string, width: number, height: number }} battlemat */
export function clearDraft(battlemat) {
  try {
    (privateDraft ? sessionStorage : localStorage).removeItem(key(battlemat));
  } catch {
    // Nothing saved that we could remove.
  }
}
