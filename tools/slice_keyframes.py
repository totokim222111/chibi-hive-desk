"""Slice the generated sheets, assemble the checkerboard, and verify PNGs."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Import the shared matte without writing a cache beside the scripts.
if __name__ == "__main__":
    sys.dont_write_bytecode = True

from extract_v03_crops import (
    ASSETS, EXPRESSIONS, HARNESSES, STATES, VIEWS, matte, padded_crop, write_manifest,
)


SIZE = 512
CONTENT_SIZE = 358
PROP_NAMES = ("wings_open", "wings_down", "crown")
# The right tip of the open wings extends past the nominal first third.
PROP_CUTS = (850, 1516)


def read_png(path):
    with Image.open(path) as image:
        if image.format != "PNG":
            raise ValueError(f"{path}: expected PNG, got {image.format}")
        image.load()
        return image.copy()


def flatten_white(sprite):
    white = Image.new("RGBA", sprite.size, "white")
    return Image.alpha_composite(white, sprite).convert("RGB")


def normalize_background(path):
    """Make the generated perimeter-connected paper white at native size."""
    source = read_png(path)
    flatten_white(matte(source)).save(path)


def border(array):
    return np.concatenate((array[0], array[-1], array[1:-1, 0], array[1:-1, -1]))


def slice_cell(sheet, box):
    sprite = matte(sheet.crop(box))
    occupied = np.count_nonzero(border(np.asarray(sprite.getchannel("A"))))
    if occupied:
        raise ValueError(f"Cell {box} touches a crop boundary at {occupied} pixel(s)")
    return sprite


def keyframe(sprite):
    subject = sprite.crop(sprite.getchannel("A").getbbox())
    factor = CONTENT_SIZE / max(subject.size)
    dimensions = tuple(round(dimension * factor) for dimension in subject.size)
    subject = subject.resize(dimensions, Image.Resampling.BICUBIC)
    frame = Image.new("RGBA", (SIZE, SIZE))
    frame.paste(subject, tuple((SIZE - dimension) // 2 for dimension in dimensions))
    return frame


def action_grid(sheet):
    return ([round(i * sheet.width / 3) for i in range(4)],
            [round(i * sheet.height / 2) for i in range(3)])


def slice_character(character):
    directory = ASSETS / "characters" / character
    sheet = read_png(directory / "action_sheet_raw.png")
    for kind in ("keyframes_white", "keyframes_rgba"):
        (directory / kind).mkdir(exist_ok=True)
    xs, ys = action_grid(sheet)
    for index, state in enumerate(STATES):
        row, col = divmod(index, 3)
        box = (xs[col], ys[row], xs[col + 1], ys[row + 1])
        sprite = keyframe(slice_cell(sheet, box))
        sprite.save(directory / "keyframes_rgba" / f"{state}.png")
        flatten_white(sprite).save(directory / "keyframes_white" / f"{state}.png")


def slice_props():
    directory = ASSETS / "props"
    sheet = read_png(directory / "bee_wings_sheet.png")
    if sheet.size != (2172, 724):
        raise ValueError(f"Prop sheet dimensions changed: {sheet.size}")
    xs = (0, *PROP_CUTS, sheet.width)
    for i, name in enumerate(PROP_NAMES):
        sprite = slice_cell(sheet, (xs[i], 0, xs[i + 1], sheet.height))
        padded_crop(sprite).save(directory / f"{name}.png")


def make_contact_sheet():
    manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
    tile, gap, label = 228, 12, 90
    width = label + gap + len(STATES) * (tile + gap)
    height = 35 + len(HARNESSES) * (tile + gap)
    contact = Image.new("RGB", (width, height), "#f7f7f5")
    draw = ImageDraw.Draw(contact)
    font_file = Path("C:/Windows/Fonts/malgun.ttf")
    font = ImageFont.truetype(str(font_file), 16)
    checker = Image.new("RGBA", (tile, tile), "#f2f2ee")
    pattern = ImageDraw.Draw(checker)
    for y in range(0, tile, 12):
        for x in range(0, tile, 12):
            if (x // 12 + y // 12) % 2:
                pattern.rectangle((x, y, x + 11, y + 11), fill="#dedfdd")
    for col, state in enumerate(STATES):
        x = label + gap + col * (tile + gap)
        draw.text((x + tile // 2, 17), state, fill="#353634", font=font, anchor="mm")
        for row, entry in enumerate(manifest["characters"].values()):
            y = 35 + row * (tile + gap)
            if col == 0:
                draw.text((label // 2, y + tile // 2), entry["display_name"],
                          fill="#353634", font=font, anchor="mm")
            sprite = read_png(ASSETS / entry["assets"]["keyframes_rgba"][state])
            preview = sprite.resize((tile, tile), Image.Resampling.BICUBIC)
            contact.paste(Image.alpha_composite(checker, preview), (x, y))
    contact.save(ASSETS / "qa_keyframes_sheet.png")


def verify_alpha(image, path):
    if image.mode != "RGBA":
        raise ValueError(f"{path}: expected RGBA, got {image.mode}")
    pixels = np.asarray(image)
    alpha = pixels[:, :, 3]
    edge = border(alpha)
    zero_border = np.count_nonzero(edge == 0)
    interior = np.count_nonzero(alpha[1:-1, 1:-1] == 255)
    partial = np.count_nonzero((alpha > 0) & (alpha < 255))
    light_opaque = np.count_nonzero((pixels[:, :, :3].min(axis=2) >= 225) & (alpha == 255))
    if zero_border != len(edge) or not interior or not partial or not light_opaque:
        raise ValueError(
            f"{path}: {image.size}, transparent border {zero_border}/{len(edge)}, "
            f"opaque interior {interior}, partial alpha {partial}, pale opaque {light_opaque}"
        )
    return zero_border, interior, partial, light_opaque


def verify_white_sheet(path):
    image = read_png(path)
    if image.mode != "RGB" or np.any(border(np.asarray(image)) != 255):
        raise ValueError(f"{path}: {image.size}, expected pure white RGB perimeter")
    return image


def verify_gutters(image, path, xs, ys):
    pixels = np.asarray(image)
    nonwhite = sum(np.count_nonzero(np.any(pixels[:, x] != 255, axis=1)) for x in xs)
    nonwhite += sum(np.count_nonzero(np.any(pixels[y, :] != 255, axis=1)) for y in ys)
    if nonwhite:
        raise ValueError(f"{path}: {image.size}, {nonwhite} nonwhite gutter pixels")


def verify():
    manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
    if set(manifest["characters"]) != set(HARNESSES):
        raise ValueError("Unexpected manifest character IDs")
    for character, harness in HARNESSES.items():
        entry = manifest["characters"][character]
        if entry["harness"] != harness or not entry["display_name"] or not entry["speech_lines"]:
            raise ValueError(f"{character}: incomplete manifest profile")
        paths = entry["assets"]
        directory = ASSETS / "characters" / character
        raw_path = directory / "action_sheet_raw.png"
        raw = verify_white_sheet(raw_path)
        xs, ys = action_grid(raw)
        verify_gutters(raw, raw_path, xs[1:-1], ys[1:-1])
        for name in VIEWS + EXPRESSIONS:
            path = directory / "sheet_crops" / f"{name}.png"
            if ASSETS / paths["sheet_crops"][name] != path:
                raise ValueError(f"{character}: manifest path mismatch for {name}")
            verify_alpha(read_png(path), path)
        stats = []
        for state in STATES:
            white_path = directory / "keyframes_white" / f"{state}.png"
            alpha_path = directory / "keyframes_rgba" / f"{state}.png"
            if (white_path != ASSETS / paths["keyframes_white"][state]
                    or alpha_path != ASSETS / paths["keyframes_rgba"][state]):
                raise ValueError(f"{character}: manifest path mismatch for {state}")
            white, rgba = verify_white_sheet(white_path), read_png(alpha_path)
            if white.size != (SIZE, SIZE) or rgba.size != (SIZE, SIZE):
                raise ValueError(f"{character}/{state}: RGB {white.size}, RGBA {rgba.size}")
            stats.append(verify_alpha(rgba, alpha_path))
            if white.tobytes() != flatten_white(rgba).tobytes():
                raise ValueError(f"{white_path}: differs from the matted sprite over white")
            left, top, right, bottom = rgba.getchannel("A").getbbox()
            if min(left, top, SIZE - right, SIZE - bottom) < (SIZE - CONTENT_SIZE) // 2:
                raise ValueError(f"{alpha_path}: foreground bounds {(left, top, right, bottom)}")
        animations = paths["anim"]
        if ASSETS / animations["directory"] != directory / "anim":
            raise ValueError(f"{character}: unexpected animation directory")
        for state, relative in animations["clips"].items():
            if (state not in STATES or ASSETS / relative != directory / "anim" / f"{state}.webm"
                    or not (ASSETS / relative).is_file()):
                raise ValueError(f"{character}: unresolved animation {state}: {relative}")
        a = np.asarray(stats)
        print(f"{character}: sheet {raw.width}x{raw.height}, 16 crops, 12 keyframes; "
              f"zero-alpha border {a[0, 0]}; opaque interior {a[:, 1].min()}..{a[:, 1].max()}; "
              f"partial alpha {a[:, 2].min()}..{a[:, 2].max()}; "
              f"pale opaque {a[:, 3].min()}..{a[:, 3].max()}")
    props = ASSETS / "props"
    prop_path = props / "bee_wings_sheet.png"
    prop_sheet = verify_white_sheet(prop_path)
    verify_gutters(prop_sheet, prop_path, PROP_CUTS, ())
    for name in PROP_NAMES:
        path = props / f"{name}.png"
        verify_alpha(read_png(path), path)
    read_png(ASSETS / "qa_keyframes_sheet.png")
    print("Verified 92 PNGs and manifest.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="Check existing outputs without writing.")
    mode.add_argument(
        "--normalize-sheets", action="store_true",
        help="Whiten the original sheet background before slicing its first generation.",
    )
    args = parser.parse_args()
    if not args.verify:
        if args.normalize_sheets:
            for character in HARNESSES:
                normalize_background(ASSETS / "characters" / character / "action_sheet_raw.png")
            normalize_background(ASSETS / "props" / "bee_wings_sheet.png")
        for character in HARNESSES:
            slice_character(character)
        slice_props()
        write_manifest()
        make_contact_sheet()
    verify()


if __name__ == "__main__":
    main()
