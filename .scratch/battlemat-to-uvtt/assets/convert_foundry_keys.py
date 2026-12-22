"""Throwaway: convert the Zeitgeist Foundry scenes in benchmark/core into UVTT answer keys.

For ticket 09 (Convert Foundry scenes into benchmark answer keys). Needs Pillow.
Run from the repo root: python .scratch/battlemat-to-uvtt/assets/convert_foundry_keys.py

Per map folder it writes:
  answer-key.uvtt         UVTT key; embeds the door-stamped image
  <image>-doors.webp      base image with closed doors drawn on (what detectors should see)
  answer-key-overlay.png  key drawn over the door-stamped image, for checking by eye
"""

import base64
import io
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

GROUND = "defaultLevel0000"
MAPS = [
    ("benchmark/core/02-painted-interior-sixth-facet", "shestaya-gran-club-2d.webp", "shestaya-gran-club-2d-door.webp"),
    ("benchmark/core/04-outdoor-lake-tower", "lake-tower-2d-ground.webp", "lake-tower-2d-door.webp"),
]


def kind(doc):
    return doc.get("flags", {}).get("recipe", {}).get("kind")


def stamp_door(img, tex, a, b, double, tex_scale):
    """Draw Foundry's door texture along segment a→b, centred on the wall line."""
    leaves = [(a, b)]
    if double:
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        leaves = [(a, mid), (b, mid)]  # second leaf mirrored: drawn from the far end inwards
    for p, q in leaves:
        length = math.dist(p, q)
        height = max(1, round(tex.height * tex_scale))
        leaf = tex.resize((max(1, round(length)), height), Image.LANCZOS)
        angle = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
        rotated = leaf.rotate(-angle, resample=Image.BICUBIC, expand=True)
        cx, cy = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        img.alpha_composite(rotated, (round(cx - rotated.width / 2), round(cy - rotated.height / 2)))


def convert(folder, image_name, door_name):
    folder = Path(folder)
    scene = json.loads((folder / "scene.foundry.json").read_text(encoding="utf8"))
    grid = scene["grid"]["size"]
    distance = scene["grid"]["distance"]
    ox = math.ceil(scene["width"] * scene["padding"] / grid) * grid
    oy = math.ceil(scene["height"] * scene["padding"] / grid) * grid

    def px(x, y):
        return (x - ox, y - oy)

    def gu(x, y):
        return {"x": round((x - ox) / grid, 4), "y": round((y - oy) / grid, 4)}

    on_ground = [w for w in scene["walls"] if GROUND in w["levels"]]
    walls = [w for w in on_ground if kind(w) == "wall" and not w["door"]]
    rails = [w for w in on_ground if kind(w) == "rail"]
    doors = [w for w in on_ground if w["door"] == 1]
    windows = [w for w in on_ground if kind(w) == "window"]
    skipped = sorted({kind(w) for w in on_ground} - {"wall", "rail", "door", "window"})
    lights = [l for l in scene["lights"] if GROUND in l["levels"]]

    def portal(w, closed):
        x1, y1, x2, y2 = w["c"]
        return {
            "position": gu((x1 + x2) / 2, (y1 + y2) / 2),
            "bounds": [gu(x1, y1), gu(x2, y2)],
            "rotation": round(math.atan2(y2 - y1, x2 - x1), 6),
            "closed": closed,
            "freestanding": False,
        }

    img = Image.open(folder / image_name).convert("RGBA")
    tex = Image.open(folder / door_name).convert("RGBA")
    for w in doors:
        x1, y1, x2, y2 = w["c"]
        tex_scale = grid / w["flags"].get("core", {}).get("textureGridSize", grid)
        stamp_door(img, tex, px(x1, y1), px(x2, y2), w["animation"]["double"], tex_scale)
    stamped_name = image_name.replace(".webp", "-doors.webp")
    img.save(folder / stamped_name, lossless=True)

    buf = io.BytesIO()
    img.save(buf, "WEBP", lossless=True)
    key = {
        "format": 0.3,
        "resolution": {
            "map_origin": {"x": 0, "y": 0},
            "map_size": {"x": img.width / grid, "y": img.height / grid},
            "pixels_per_grid": grid,
        },
        "line_of_sight": [[gu(*w["c"][:2]), gu(*w["c"][2:])] for w in walls],
        "objects_line_of_sight": [[gu(*w["c"][:2]), gu(*w["c"][2:])] for w in rails],
        "portals": [portal(w, True) for w in doors] + [portal(w, False) for w in windows],
        "environment": {"baked_lighting": True, "ambient_light": "ffffffff"},
        "lights": [
            {
                "position": gu(l["x"], l["y"]),
                "range": l["config"]["dim"] / distance,
                "intensity": round(l["config"]["alpha"] / 0.05, 3),
                "color": "ff" + l["config"]["color"].lstrip("#"),
                "shadows": True,
            }
            for l in lights
        ],
        "software": "enrich-uvtt convert_foundry_keys.py (from " + folder.name + "/scene.foundry.json)",
        "image": base64.b64encode(buf.getvalue()).decode(),
    }
    (folder / "answer-key.uvtt").write_text(json.dumps(key), encoding="utf8")

    overlay = img.copy()
    d = ImageDraw.Draw(overlay)
    for w in walls:
        d.line([px(*w["c"][:2]), px(*w["c"][2:])], fill=(255, 0, 255, 255), width=5)
    for w in rails:
        d.line([px(*w["c"][:2]), px(*w["c"][2:])], fill=(255, 255, 0, 255), width=5)
    for w in doors:
        d.line([px(*w["c"][:2]), px(*w["c"][2:])], fill=(0, 255, 0, 255), width=9)
    for w in windows:
        d.line([px(*w["c"][:2]), px(*w["c"][2:])], fill=(0, 200, 255, 255), width=9)
    for l in lights:
        x, y = px(l["x"], l["y"])
        r = l["config"]["dim"] / distance * grid
        d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 140, 0, 255), width=3)
        d.ellipse([x - 12, y - 12, x + 12, y + 12], fill=(255, 140, 0, 255))
    overlay.convert("RGB").save(folder / "answer-key-overlay.png")

    size = key["resolution"]["map_size"]
    points = [p for seg in key["line_of_sight"] + [pt["bounds"] for pt in key["portals"]] for p in seg]
    points += [l["position"] for l in key["lights"]]
    outside = [p for p in points if not (0 <= p["x"] <= size["x"] and 0 <= p["y"] <= size["y"])]
    print(f"{folder.name}: offset ({ox}, {oy}), image {img.size}, ppg {grid}, map_size {size}")
    print(f"  walls {len(walls)}, rails {len(rails)}, doors {len(doors)}, windows {len(windows)}, "
          f"lights {len(lights)} ({', '.join(kind(l) or '?' for l in lights)}), "
          f"skipped kinds {skipped}, points outside image {len(outside)}")


if __name__ == "__main__":
    for m in MAPS:
        convert(*m)
