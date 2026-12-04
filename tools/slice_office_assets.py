"""Slice and verify the office carry and prop sheets using the shared border matte."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from extract_v03_crops import ASSETS, HARNESSES, STATES, matte
from slice_keyframes import border, flatten_white, read_png


SIZE = 512
CARRY_SPAN = 358
PROP_SPAN = 432
CARRY_SHEET = ASSETS / "characters" / "carry_sheet_raw.png"
PROP_SHEET = ASSETS / "props" / "office_props_sheet.png"
MANIFEST = ASSETS / "manifest.json"
QA_SHEET = ASSETS / "qa_office_assets.png"
PROPS = ("office_desk", "office_inbox", "office_plant", "office_coffee")
# Centers of 3x3 light interior samples in the approved 512px carry frames.
CARRY_DETAILS = {
    "gemhwang": {"blouse": (285, 306), "paper": (361, 273)},
    "claude": {"blouse": (275, 300), "paper": (359, 269)},
    "chatjip": {"hair": (190, 158), "jacket": (244, 296), "paper": (345, 264)},
}


def check_pixels(actual, expected, path):
    if actual.mode != expected.mode or actual.size != expected.size:
        raise ValueError(
            f"{path}: got {actual.mode} {actual.size}, "
            f"expected {expected.mode} {expected.size}"
        )
    actual_pixels, expected_pixels = np.asarray(actual), np.asarray(expected)
    differing = np.count_nonzero(np.any(actual_pixels != expected_pixels, axis=2))
    if differing:
        raise ValueError(f"{path}: {differing} pixels differ from the expected image")


def slice_strip(path, count, *, canonicalize=False):
    source = read_png(path)
    if source.mode != "RGB":
        raise ValueError(f"{path}: expected RGB sheet, got {source.mode}")
    cuts = [round(index * source.width / count) for index in range(count + 1)]
    white_sheet = source.copy()
    subjects = []
    for index, (left, right) in enumerate(zip(cuts[:-1], cuts[1:], strict=True), 1):
        cell = source.crop((left, 0, right, source.height))
        sprite = matte(cell)
        alpha = np.asarray(sprite.getchannel("A"))
        obstructed = np.count_nonzero(border(alpha))
        if obstructed:
            raise ValueError(
                f"{path}: cell {index} has {obstructed} foreground perimeter pixels"
            )
        # Whiten the perimeter-connected backdrop while retaining the original
        # image samples on both the anti-aliased outline and inside the drawing.
        exterior = Image.fromarray((alpha == 0).astype(np.uint8) * 255)
        cell.paste("white", mask=exterior)
        white_sheet.paste(cell, (left, 0))
        subjects.append(sprite.crop(sprite.getchannel("A").getbbox()))
    if not canonicalize:
        check_pixels(source, white_sheet, path)
    return white_sheet, subjects


def square_sprite(subject, scale):
    dimensions = tuple(round(length * scale) for length in subject.size)
    resized = subject.resize(dimensions, Image.Resampling.BICUBIC)
    sprite = Image.new("RGBA", (SIZE, SIZE))
    sprite.paste(resized, tuple((SIZE - length) // 2 for length in dimensions))
    return sprite


def carry_paths(character):
    return (
        f"characters/{character}/keyframes_white/carry.png",
        f"characters/{character}/keyframes_rgba/carry.png",
    )


def check_manifest(manifest, *, published):
    characters = manifest["characters"]
    if set(characters) != set(HARNESSES):
        raise ValueError(f"{MANIFEST}: unexpected character IDs")
    for character, entry in characters.items():
        assets = entry["assets"]
        directory = f"characters/{character}/anim"
        expected_clips = {state: f"{directory}/{state}.webp" for state in STATES}
        anim = assets["anim"]
        if anim["directory"] != directory or anim["clips"] != expected_clips:
            raise ValueError(f"{character}: original animation directory or six clip paths differ")
        for relative in anim["clips"].values():
            with Image.open(ASSETS / relative) as image:
                if image.format != "WEBP":
                    raise ValueError(f"{relative}: expected WEBP, got {image.format}")
        if published:
            white, rgba = carry_paths(character)
            if (assets["keyframes_white"].get("carry") != white
                    or assets["keyframes_rgba"].get("carry") != rgba):
                raise ValueError(f"{character}: carry manifest paths differ")
    if published and manifest.get("office_props") != office_prop_paths():
        raise ValueError(f"{MANIFEST}: office prop paths differ")


def office_prop_paths():
    return {name: f"props/{name}.png" for name in PROPS}


def publish_manifest():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    check_manifest(manifest, published=False)
    for character, entry in manifest["characters"].items():
        white, rgba = carry_paths(character)
        entry["assets"]["keyframes_white"]["carry"] = white
        entry["assets"]["keyframes_rgba"]["carry"] = rgba
    manifest["office_props"] = office_prop_paths()
    # Publish the manifest only after the referenced files are written.
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=MANIFEST.parent, suffix=".json", delete=False
    ) as file:
        staging = Path(file.name)
    try:
        staging.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        staging.replace(MANIFEST)
    finally:
        staging.unlink(missing_ok=True)


def contact_sheet(carries, props):
    tile, gap, label_height = 256, 16, 28
    width = 4 * tile + 5 * gap
    row_height = tile + label_height + gap
    sheet = Image.new("RGB", (width, 2 * row_height + gap), "#f7f6f2")
    font = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", 15)
    labels = ImageDraw.Draw(sheet)
    checker = Image.new("RGBA", (tile, tile), "#f1f1ee")
    squares = ImageDraw.Draw(checker)
    for y in range(0, tile, 16):
        for x in range(0, tile, 16):
            if (x // 16 + y // 16) % 2:
                squares.rectangle((x, y, x + 15, y + 15), fill="#d0d2d0")
    for row, sprites in enumerate((carries, props)):
        x = (width - (len(sprites) * (tile + gap) - gap)) // 2
        y = gap + row * row_height
        for label, sprite in sprites.items():
            preview = sprite.resize(checker.size, Image.Resampling.BICUBIC)
            sheet.paste(Image.alpha_composite(checker, preview), (x, y))
            labels.text((x + tile // 2, y + tile + label_height // 2), label,
                        fill="#353333", font=font, anchor="mm")
            x += tile + gap
    return sheet


def build_assets(carry_source, prop_source, *, canonicalize):
    carry_sheet, characters = slice_strip(carry_source, len(HARNESSES),
                                          canonicalize=canonicalize)
    prop_sheet, furniture = slice_strip(prop_source, len(PROPS), canonicalize=canonicalize)
    carries = {name: square_sprite(subject, CARRY_SPAN / max(subject.size))
               for name, subject in zip(HARNESSES, characters, strict=True)}
    prop_scale = PROP_SPAN / max(max(subject.size) for subject in furniture)
    props = {name: square_sprite(subject, prop_scale)
             for name, subject in zip(PROPS, furniture, strict=True)}
    files = {CARRY_SHEET: carry_sheet, PROP_SHEET: prop_sheet}
    for name, sprite in carries.items():
        white, rgba = carry_paths(name)
        files[ASSETS / white] = flatten_white(sprite)
        files[ASSETS / rgba] = sprite
    for name, relative in office_prop_paths().items():
        files[ASSETS / relative] = props[name]
    files[QA_SHEET] = contact_sheet(carries, props)
    return files


def verify_carry_details(pixels, path):
    character = path.parent.parent.name
    for detail, (x, y) in CARRY_DETAILS[character].items():
        sample = pixels[y - 1:y + 2, x - 1:x + 2]
        intact = np.count_nonzero(
            (sample[:, :, :3].min(axis=2) >= 227) & (sample[:, :, 3] == 255)
        )
        if intact != 9:
            raise ValueError(
                f"{path}: {detail} at ({x}, {y}) has {intact}/9 pale, fully opaque pixels"
            )


def verify_sprite(image, path):
    pixels = np.asarray(image)
    alpha = pixels[:, :, 3]
    rim = border(alpha)
    transparent = np.count_nonzero(rim == 0)
    opaque = np.count_nonzero(alpha == 255)
    partial = np.count_nonzero((alpha > 0) & (alpha < 255))
    pale_opaque = np.count_nonzero((pixels[:, :, :3].min(axis=2) >= 230) & (alpha == 255))
    left, top, right, bottom = image.getchannel("A").getbbox()
    margins = (left, top, SIZE - right, SIZE - bottom)
    carry = path.name == "carry.png"
    max_span = CARRY_SPAN if carry else PROP_SPAN
    span = max(right - left, bottom - top)
    metrics = (
        f"{image.width}x{image.height}, clear border {transparent}/{len(rim)}, "
        f"opaque {opaque}, pale opaque {pale_opaque}, edge alpha {partial}, margins {margins}"
    )
    if (transparent != len(rim) or not opaque or not partial
            or span > max_span or (carry and (span != CARRY_SPAN or not pale_opaque))
            or abs(margins[0] - margins[2]) > 1 or abs(margins[1] - margins[3]) > 1):
        raise ValueError(f"{path}: {metrics}")
    if carry:
        verify_carry_details(pixels, path)
    print(f"{path.relative_to(ASSETS).as_posix()}: {metrics}")


def verify(files):
    check_manifest(json.loads(MANIFEST.read_text(encoding="utf-8")), published=True)
    for path, expected in files.items():
        image = read_png(path)
        check_pixels(image, expected, path)
        if image.mode == "RGBA":
            verify_sprite(image, path)
    print("Carry interior detail samples: 63/63 pale pixels fully opaque")
    print(f"Verified {len(files)} PNGs and manifest.json with {len(HARNESSES) * len(STATES)} original WebP clips")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Verify existing files without writing.")
    parser.add_argument("--carry-source", type=Path, help="Original ImageGen carry sheet.")
    parser.add_argument("--props-source", type=Path, help="Original ImageGen prop sheet.")
    args = parser.parse_args()
    importing = args.carry_source is not None or args.props_source is not None
    if importing and (args.verify or args.carry_source is None or args.props_source is None):
        parser.error("Supply both source sheets together for generation.")
    check_manifest(json.loads(MANIFEST.read_text(encoding="utf-8")), published=args.verify)
    files = build_assets(
        args.carry_source or CARRY_SHEET, args.props_source or PROP_SHEET,
        canonicalize=importing,
    )
    if not args.verify:
        for character in HARNESSES:
            _, rgba = carry_paths(character)
            verify_carry_details(np.asarray(files[ASSETS / rgba]), ASSETS / rgba)
        for path, image in files.items():
            if importing or path not in (CARRY_SHEET, PROP_SHEET):
                image.save(path)
        publish_manifest()
    verify(files)


if __name__ == "__main__":
    main()
