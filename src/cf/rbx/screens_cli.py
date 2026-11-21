"""Build the family screen library with python -m cf.rbx.screens_cli [--output DIR]."""

from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from cf.library.files import atomic_write
from cf.rbx import series_root
from cf.rbx.screens_art import INK, SCREEN_SIZES, WHITE, _font, draw_screen


def _save_png(image, path):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    atomic_write(path, buffer.getvalue())


def build_screens(output: Path) -> Path:
    """Write native-size PNGs, their labelled sheet and a relative-path manifest."""
    columns = 4
    rows = (len(SCREEN_SIZES) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * 384, rows * 259), INK)
    draw = ImageDraw.Draw(sheet)
    manifest = {}
    for i, key in enumerate(SCREEN_SIZES):
        img = draw_screen(key)
        filename = f"{key}.png"
        _save_png(img, output / filename)
        manifest[key] = {"png": filename, "size": list(img.size)}
        thumb = ImageOps.contain(img, (360, 207), Image.Resampling.LANCZOS)
        x, y = i % columns * 384, i // columns * 259
        left = x + (384 - thumb.width) // 2
        top = y + 12 + (207 - thumb.height) // 2
        if thumb.mode == "RGBA":
            draw.rectangle((left, top, left + thumb.width - 1, top + thumb.height - 1), fill="#526676")
            sheet.paste(thumb, (left, top), thumb)
        else:
            sheet.paste(thumb, (left, top))
        draw.text((x + 12, y + 224), key, fill=WHITE, font=_font(18, "title"))
    _save_png(sheet, output / "contact-sheet.png")
    path = output / "screens.json"
    atomic_write(path, (json.dumps(manifest, indent=2) + "\n").encode())
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    print(build_screens(args.output or series_root() / "screens"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
