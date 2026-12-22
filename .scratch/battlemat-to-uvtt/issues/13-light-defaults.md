# Light defaults

Type: grilling
Status: resolved

## Question

What range, colour, intensity, and shadows does a detected light get, and is the global/ambient light setting worth keeping? [Detection approach bake-off](05-detection-bake-off.md) detects lights as small bright warm blobs (flames), so every detected light starts as one kind: a flame. Lights are scored on position only ([Convert Foundry scenes into benchmark answer keys](09-convert-foundry-answer-keys.md)), so the defaults are a GM-experience choice, not an accuracy target.

The two importers read the fields differently ([How Smoke & Spectre imports UVTT](08-smoke-and-spectre-import.md), [UVTT format: what walls, portals, and lights can express](01-uvtt-format-capabilities.md)):

- **Range:** Foundry reads it as grid units (dim radius = range × grid distance), while Smoke reads it as feet.
- **Intensity:** this is transparency in Foundry and edge softness in Smoke.
- **Colour:** it must be `ffRRGGBB`.
- **Shadows and environment fields:** Foundry ignores shadows, and both importers ignore the environment fields.

Decide:

- the default range, colour, intensity, and shadows for a detected flame, and whether the size or colour of the detected blob changes any of them;
- the defaults for a light the GM places by hand;
- which unit the range field uses in the review UI, given that Smoke is the tested target;
- whether to keep, drop, or hide the ambient light setting.

## Comments

**2026-11-20, grilling round 1 (asked, unanswered: the GM was unavailable).** These are recommendations only, not decisions. Restart the grilling with the GM from here.

Facts: in Foundry, dim = range × grid distance and bright = dim / 2, so range 8 on a 5 ft grid gives 20 ft bright and 40 ft dim (a standard torch). Smoke reads the same 8 as 8 ft. Intensity 1 means alpha 0.05 in Foundry and full natural falloff in Smoke. Dungeondraft's default of 3 gives a very soft edge in Smoke.

1. **Range unit in the review UI.** Recommended: grid squares, with a read-only hint ("≈ 40 ft dim in Foundry"). No Smoke compensation in the file.
2. **Default values for a detected flame.** Recommended: range 8, intensity 1, colour `ffffb450`, shadows true.
3. **Vary the defaults by blob size or colour?** Recommended: no. Every light gets the same defaults and the GM adjusts them in review.
4. **Defaults for a hand-placed light.** Recommended: the same as a detected flame.
5. **Ambient setting.** Recommended: drop it from the UI. Always write `environment: {baked_lighting: true, ambient_light: "ffffffff"}`, and update the map's Notes to match.

**2026-11-20, grilling round 2 with the GM.** The GM answered rounds 1 and 2 and confirmed the summary below.

## Answer

- **Same defaults for every light.** Detected flames and hand-placed lights both start at range 8 grid squares, intensity 1, colour `ffffb450`, and shadows `true`. The size and colour of the detected blob don't change them, and the GM adjusts in review.
- **Export target toggle.** This is a per-draft setting: **Smoke & Spectre** (the default) or **Foundry**.
  - The draft stores each light's range in grid squares. The review UI shows and edits it in the target's unit: feet for Smoke, squares for Foundry.
  - Export writes the range in the target's unit. For Smoke that's squares × feet-per-square, rounded to an integer because Smoke truncates. For Foundry it's squares.
  - Toggling converts every light, GM-edited ones included, with no loss. The default flame shows as 40 ft for Smoke and 8 squares for Foundry.
- **Feet per square.** UVTT has no field for it, so it's a draft setting that defaults to 5.
- **Other fields.** Intensity, colour, and shadows are the same for both targets. Colour and shadows are always written even though Smoke ignores them, so the file stays compliant.
- **Ambient.** It stays as an optional global setting, collapsed in the lights step, with a note that neither Smoke nor Foundry reads `environment`. It defaults to `baked_lighting: true` and `ambient_light: "ffffffff"`.
- **Glossary.** "Export target" has been added.
