"""Extract the three v03 chibi turnaround and expression sets, with alpha."""

import os
from pathlib import Path
import json
import re

import numpy as np
from PIL import Image
from scipy import ndimage


ASSETS = Path(__file__).resolve().parents[1] / "assets"
MASTER = Path(os.environ.get("AI_CAST_V03_DIR", "./v03-master-sheets"))
VIEWS = ("front", "angle45", "side", "back")
STATES = ("idle", "working", "research", "done", "alert", "sleep")
EXPRESSIONS = tuple(f"expr_{number:02d}" for number in range(1, 13))
HARNESSES = {"gemhwang": "antigravity", "claude": "claude", "chatjip": "codex"}

# Measured in the 1672 x 941 originals. Divider gaps are intentionally excluded.
LAYOUTS = {
    "gemhwang": {
        "views": ((0, 448, 97, 511), (448, 871, 97, 511),
                  (871, 1220, 97, 511), (1220, 1672, 97, 511)),
        "expressions": ((0, 282), (285, 557), (560, 835), (838, 1112),
                        (1115, 1388), (1392, 1672)),
        "rows": ((521, 729), (733, 934)),
        "floor_y": 486,
    },
    "claude": {
        "views": ((0, 430, 98, 502), (430, 849, 98, 502),
                  (849, 1230, 98, 502), (1230, 1672, 98, 502)),
        "expressions": ((0, 278), (281, 556), (560, 834), (837, 1112),
                        (1115, 1391), (1395, 1672)),
        "rows": ((537, 737), (763, 936)),
        "floor_y": 474,
    },
    "chatjip": {
        "views": ((0, 418, 103, 505), (418, 819, 103, 505),
                  (819, 1237, 103, 505), (1237, 1672, 103, 505)),
        "expressions": ((0, 279), (283, 557), (561, 834), (838, 1111),
                        (1115, 1388), (1393, 1672)),
        "rows": ((541, 731), (763, 936)),
        "floor_y": 465,
    },
}


def matte(image, *, seed_bottom=True, extra_background=None):
    """Flood pale background from the perimeter, then unblend its narrow edge."""
    rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
    light = rgb.min(axis=2)
    pale = (light >= 246) & (np.ptp(rgb, axis=2) <= 8)
    if extra_background is not None:
        pale |= extra_background
    seeds = np.zeros(pale.shape, dtype=bool)
    seeds[0, :] = seeds[:, 0] = seeds[:, -1] = True
    if seed_bottom:
        seeds[-1, :] = True
    background = ndimage.binary_propagation(seeds & pale, mask=pale)
    distance = ndimage.distance_transform_edt(~background)
    interior = distance >= 2.25
    if not interior.any():
        raise ValueError("No solid foreground found in crop")

    # Estimate edge coverage using a nearby solid color. A narrow band keeps
    # enclosed whites and interior linework at their original RGB and alpha.
    edge_y, edge_x = np.nonzero((distance > 0) & ~interior)
    _, nearest = ndimage.distance_transform_edt(~interior, return_indices=True)
    source = rgb[edge_y, edge_x].astype(float)
    solid = rgb[nearest[0, edge_y, edge_x], nearest[1, edge_y, edge_x]]
    ink = 255.0 - solid
    residual = 255.0 - source
    coverage = (ink * residual).sum(axis=1) / np.maximum((ink * ink).sum(axis=1), 1)
    coverage = np.maximum(coverage, residual.max(axis=1) / 255.0)
    mismatch = np.linalg.norm(residual - coverage[:, None] * ink, axis=1)
    coverage[(mismatch > 17) | (ink.max(axis=1) < 22)] = 1.0
    coverage = np.minimum(1.0, coverage)
    coverage = np.maximum(1, np.round(255 * coverage)) / 255

    rgba = np.empty((*pale.shape, 4), dtype=np.uint8)
    rgba[:, :, :3] = rgb
    rgba[:, :, 3] = 255
    rgba[background] = 0
    rgba[edge_y, edge_x, :3] = np.clip(
        np.round(255 - residual / coverage[:, None]), 0, 255
    ).astype(np.uint8)
    rgba[edge_y, edge_x, 3] = np.round(coverage * 255).astype(np.uint8)
    return Image.fromarray(rgba)


def ground_shadow(image, first_row, character):
    """Mark only the master sheet's pale floor ellipse as floodable."""
    rgb = np.asarray(image, dtype=np.int16)
    red, green, blue = np.moveaxis(rgb, -1, 0)
    floor = np.arange(image.height)[:, None] >= first_row
    if character == "claude":
        tint = ((green >= 222) & (red > green) & (red >= blue)
                & (red - green <= 20) & (blue >= green))
    elif character == "chatjip":
        tint = ((red >= 197) & (red <= green) & (green <= blue)
                & (blue >= 239) & (blue - red <= 54))
    else:
        tint = ((red >= 215) & (green >= 216) & (blue >= 232)
                & (blue - red >= 5) & (blue - red <= 25))
    return floor & tint


def padded_crop(image, padding=8):
    box = image.getchannel("A").getbbox()
    if box is None:
        raise ValueError("Empty sprite")
    subject = image.crop(box)
    canvas = Image.new("RGBA", (subject.width + 2 * padding, subject.height + 2 * padding))
    canvas.paste(subject, (padding, padding))
    return canvas


def extract(character):
    layout = LAYOUTS[character]
    with Image.open(MASTER / character / "master-chibi-v03.png") as source:
        if source.size != (1672, 941):
            raise ValueError(f"{character}: unexpected master size {source.size}")
        sheet = source.convert("RGB")
    out = ASSETS / "characters" / character / "sheet_crops"
    out.mkdir(parents=True, exist_ok=True)
    for name, (left, right, top, bottom) in zip(VIEWS, layout["views"], strict=True):
        cell = sheet.crop((left, top, right, bottom))
        shadow = ground_shadow(cell, layout["floor_y"] - top, character)
        padded_crop(matte(cell, extra_background=shadow)).save(out / f"{name}.png")
    cells = [(left, top, right, bottom) for top, bottom in layout["rows"]
             for left, right in layout["expressions"]]
    for name, box in zip(EXPRESSIONS, cells, strict=True):
        # Expression artwork stops at the row's lower edge in the originals.
        padded_crop(matte(sheet.crop(box), seed_bottom=False)).save(out / f"{name}.png")
    print(f"{character}: {len(VIEWS) + len(EXPRESSIONS)} master crops")


def write_manifest():
    profiles = {
        profile["id"]: profile
        for profile in json.loads((MASTER / "characters.json").read_text(encoding="utf-8"))
    }
    personality = (MASTER / "성격표.md").read_text(encoding="utf-8")
    characters = {}
    for character, harness in HARNESSES.items():
        profile = profiles[character]
        section = personality.split(f"## {profile['name']} ·", 1)[1].split("\n## ", 1)[0]
        lines = re.findall(r"^- “([^”]+)”$", section, re.MULTILINE)
        if not lines:
            raise ValueError(f"{character}: no v03 speech examples")
        directory = f"characters/{character}"
        characters[character] = {
            "display_name": profile["name"],
            "harness": harness,
            "theme_accent": profile["tone"],
            "speech_lines": lines,
            "assets": {
                "anim": {
                    "directory": f"{directory}/anim",
                    "clips": {
                        state: f"{directory}/anim/{state}.webm"
                        for state in STATES
                        if (ASSETS / directory / "anim" / f"{state}.webm").is_file()
                    },
                },
                "keyframes_rgba": {
                    state: f"{directory}/keyframes_rgba/{state}.png"
                    for state in STATES
                    if (ASSETS / directory / "keyframes_rgba" / f"{state}.png").is_file()
                },
                "keyframes_white": {
                    state: f"{directory}/keyframes_white/{state}.png"
                    for state in STATES
                    if (ASSETS / directory / "keyframes_white" / f"{state}.png").is_file()
                },
                "sheet_crops": {
                    name: f"{directory}/sheet_crops/{name}.png" for name in VIEWS + EXPRESSIONS
                },
            },
        }
    manifest = {"version": 1, "characters": characters}
    (ASSETS / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    for character in HARNESSES:
        extract(character)
    write_manifest()
