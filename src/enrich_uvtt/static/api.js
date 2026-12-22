// @ts-check

/**
 * Calls to the stateless backend. Every call carries the battlemat image; the server keeps nothing.
 * Each resolves to `{ ok, body, error }`: the parsed JSON response, plus the server's message
 * when the call failed with one.
 */

/**
 * @param {string} url
 * @param {Blob} image
 * @param {Record<string, string>} fields
 * @returns {Promise<{ ok: boolean, body: any, error: string | null }>}
 */
async function post(url, image, fields = {}) {
  const form = new FormData();
  form.append("file", image, image instanceof File ? image.name : "battlemat");
  for (const [name, value] of Object.entries(fields)) form.append(name, value);
  const resp = await fetch(url, { method: "POST", body: form });
  const body = await resp.json();
  const error = !resp.ok && typeof body.detail === "string" ? body.detail : null;
  return { ok: resp.ok, body, error };
}

/**
 * Checks the image and detects its grid: pixel size, top size, and runner-up sizes.
 * @param {Blob} image
 */
export function detectGrid(image) {
  return post("/api/grid", image);
}

/**
 * @param {Blob} image
 * @param {number} pixelsPerGrid the confirmed grid
 * @param {string | null} wallStrategy null lets the detector pick
 */
export function detect(image, pixelsPerGrid, wallStrategy) {
  return post("/api/detect", image, {
    pixels_per_grid: String(pixelsPerGrid),
    ...(wallStrategy ? { wall_strategy: wallStrategy } : {}),
  });
}

/**
 * @param {Blob} image
 * @param {number} pixelsPerGrid the confirmed grid
 * @param {string} wallStrategy
 */
export function redetectWalls(image, pixelsPerGrid, wallStrategy) {
  return post("/api/redetect-walls", image, {
    pixels_per_grid: String(pixelsPerGrid),
    wall_strategy: wallStrategy,
  });
}

/**
 * @param {Blob} image
 * @param {object} draft the reviewed draft plus per-draft settings, in the export request shape
 */
export function exportUvtt(image, draft) {
  return post("/api/export", image, { draft: JSON.stringify(draft) });
}

/**
 * The battlemat named on the command line, if any.
 * @returns {Promise<File | null>}
 */
export async function launchBattlemat() {
  const launch = await (await fetch(`/api/launch${location.search}`)).json();
  if (!launch.open) return null;
  const resp = await fetch(`/api/launch/image${location.search}`);
  if (!resp.ok) return null;
  const blob = await resp.blob();
  return new File([blob], launch.name, { type: blob.type });
}
