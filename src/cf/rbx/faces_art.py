"""Draw the original Roblox family face decals with Pillow.

Run `PYTHONPATH=src python -m cf.rbx.faces_art [--output DIR]` to rebuild the
library. The manifest's `faces` array maps episode keys to relative PNG paths.
Rows with `variant_of` are alternate decals for the named base key. A binding
can select them for an interjection while the episode uses the base key.
The `mouth` field describes jaw state. Smiles with clenched teeth are closed.
A row with `blink_of` is the named face with its eyes shut; the episode builder flashes it
for an automatic blink and an episode never names it.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
import json
from math import cos, sin, tau
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from cf.library.files import atomic_write
from cf.rbx.episode import FACE_KEYS_EP1
from cf.rbx import series_root

HEAD_PX = 128
DECAL_PX = 512
_SCALE = 2 * DECAL_PX // HEAD_PX

INK = "#130f11"
WHITE = "#fffcf4"
TONGUE = "#f08792"
TEAR = "#71d6ff"
TEAR_LIGHT = "#e0faff"
FLUSH = "#df5c51"
YELLOW = "#ffd544"

Point = tuple[float, float]
Cubic = tuple[float, float, float, float, float, float]


class _Decal:
    def __init__(self) -> None:
        size = HEAD_PX * _SCALE
        self.image = Image.new("RGBA", (size, size))
        self.draw = ImageDraw.Draw(self.image)

    def _point(self, point: Point) -> tuple[int, int]:
        x, y = point
        return round(x * _SCALE), round(y * _SCALE)

    def oval(
        self, x: float, y: float, rx: float, ry: float, *, fill: str = INK, width: float = 0,
    ) -> None:
        self.draw.ellipse(
            (self._point((x - rx, y - ry)), self._point((x + rx, y + ry))),
            fill=fill, outline=INK if width else None, width=round(width * _SCALE),
        )

    def line(self, *points: Point, width: float = 3, fill: str = INK) -> None:
        pixels = [self._point(p) for p in points]
        self.draw.line(pixels, fill=fill, width=round(width * _SCALE), joint="curve")
        for x, y in points[0], points[-1]:
            self.oval(x, y, width / 2, width / 2, fill=fill)

    def _curve_points(self, start: Point, segments: tuple[Cubic, ...]) -> list[Point]:
        points = [start]
        for ax, ay, bx, by, x, y in segments:
            sx, sy = points[-1]
            for sample in range(1, 25):
                t = sample / 24
                u = 1 - t
                points.append((
                    u**3 * sx + 3 * u**2 * t * ax + 3 * u * t**2 * bx + t**3 * x,
                    u**3 * sy + 3 * u**2 * t * ay + 3 * u * t**2 * by + t**3 * y,
                ))
        return points

    def curve(self, start: Point, *segments: Cubic, width: float = 3, fill: str = INK) -> None:
        self.line(*self._curve_points(start, segments), width=width, fill=fill)

    def shape(self, start: Point, *segments: Cubic, fill: str = INK, width: float = 0) -> None:
        points = self._curve_points(start, segments)
        self.draw.polygon([self._point(p) for p in points], fill=fill)
        if width:
            self.line(*points, start, width=width)

    def render(self) -> Image.Image:
        return self.image.resize((DECAL_PX, DECAL_PX), Image.Resampling.LANCZOS)


def _plain_eyes(d: _Decal, *, y: float = 52) -> None:
    d.oval(47, y, 4.2, 7)
    d.oval(81, y, 4.2, 7)


def _drop(d: _Decal, x: float, y: float, *, size: float = 1) -> None:
    d.shape(
        (x - 2 * size, y - 13 * size),
        (x + 2 * size, y - 8 * size, x + 8 * size, y - 1 * size, x + 7 * size, y + 4 * size),
        (x + 5 * size, y + 11 * size, x - 6 * size, y + 10 * size, x - 7 * size, y + 3 * size),
        (x - 8 * size, y - 2 * size, x - 4 * size, y - 8 * size, x - 2 * size, y - 13 * size),
        fill=TEAR, width=2.3,
    )
    d.oval(x - 2.6 * size, y + 1.5 * size, 1.5 * size, 2.2 * size, fill=TEAR_LIGHT)


def _neutral(d: _Decal) -> None:
    _plain_eyes(d)
    d.curve((51, 77), (57, 82, 71, 82, 77, 77), width=3.8)


def _blink(d: _Decal) -> None:
    d.curve((41, 53), (44, 57, 50, 57, 53, 53), width=3.8)
    d.curve((75, 53), (78, 57, 84, 57, 87, 53), width=3.8)
    d.curve((51, 77), (57, 82, 71, 82, 77, 77), width=3.8)


def _smile(d: _Decal) -> None:
    d.curve((37, 55), (40, 45, 51, 43, 57, 53), width=4)
    d.curve((71, 53), (77, 43, 88, 45, 91, 55), width=4)
    d.curve((43, 72), (51, 90, 76, 93, 85, 71), width=4.2)
    d.line((38, 73), (43, 71), width=2.5)
    d.line((85, 71), (90, 73), width=2.5)


def _grin_smug(d: _Decal) -> None:
    d.curve((34, 40), (43, 34, 53, 36, 59, 40), width=3)
    d.curve((72, 37), (78, 31, 89, 30, 95, 34), width=3)
    d.shape(
        (36, 50), (42, 53, 52, 53, 58, 50), (56, 64, 40, 65, 36, 50),
        fill=WHITE, width=2.8,
    )
    d.shape(
        (71, 48), (79, 49, 89, 46, 94, 43), (94, 57, 79, 63, 71, 48),
        fill=WHITE, width=2.8,
    )
    d.oval(49, 55, 3, 4)
    d.oval(85, 51, 3, 4)
    d.shape(
        (46, 77), (57, 79, 79, 76, 89, 66), (86, 84, 71, 91, 57, 88),
        (52, 87, 48, 82, 46, 77), fill=WHITE, width=3.2,
    )
    d.curve((58, 83), (70, 84, 81, 78, 86, 74), width=1.7)
    d.curve((85, 64), (88, 63, 92, 65, 94, 68), width=2.6)


def _side_eye(d: _Decal) -> None:
    d.curve((35, 38), (40, 32, 51, 30, 59, 34), width=3.3)
    d.curve((73, 43), (80, 41, 87, 42, 91, 44), width=3.1)
    d.shape(
        (36, 50), (44, 44, 55, 45, 62, 51), (60, 61, 43, 64, 36, 50),
        fill=WHITE, width=3.2,
    )
    d.shape(
        (69, 53), (76, 49, 85, 49, 93, 52), (90, 63, 76, 65, 69, 53),
        fill=WHITE, width=3.2,
    )
    d.oval(44, 53, 4, 5)
    d.oval(77, 56, 4, 4.4)
    d.curve((51, 77), (59, 76, 67, 79, 78, 75), width=3.9)


def _suspicious(d: _Decal, *, opened: bool = False) -> None:
    d.curve((33, 41), (41, 41, 54, 44, 59, 48), width=4.3)
    d.curve((73, 39), (76, 30, 85, 27, 94, 32), width=3.7)
    d.curve((34, 55), (40, 50, 49, 54, 57, 56), width=4)
    d.shape(
        (70, 54), (76, 44, 91, 44, 96, 54), (90, 64, 76, 65, 70, 54),
        fill=WHITE, width=3,
    )
    d.oval(82, 54, 3.8, 5)
    if opened:
        d.shape((51, 80), (56, 72, 70, 71, 76, 76), (72, 84, 60, 87, 51, 80))
    else:
        d.curve((50, 81), (58, 74, 69, 74, 78, 76), width=3.8)
    d.line((84, 73), (86, 77), width=2.2)


def _shocked(d: _Decal) -> None:
    d.curve((35, 36), (41, 29, 51, 28, 57, 34), width=3.4)
    d.curve((74, 31), (81, 25, 92, 28, 96, 34), width=3.4)
    d.oval(47, 52, 12, 14, fill=WHITE, width=3.4)
    d.oval(82, 49, 13, 15, fill=WHITE, width=3.4)
    d.oval(49, 53, 3.2, 4.4)
    d.oval(81, 50, 3.2, 4.4)
    d.oval(65, 80, 9, 12)
    d.oval(65, 86, 4, 2.8, fill=TONGUE)


def _scream(d: _Decal, *, mouth: str = "open") -> None:
    d.curve((34, 43), (40, 41, 51, 31, 52, 26), width=3.8)
    d.curve((75, 25), (77, 32, 86, 39, 93, 41), width=3.8)
    d.line((34, 52), (53, 57), (35, 64), width=4)
    d.line((94, 52), (75, 57), (93, 64), width=4)
    if mouth == "closed":
        d.shape(
            (43, 83), (44, 73, 53, 69, 65, 70), (78, 69, 87, 75, 88, 84),
            (77, 88, 54, 88, 43, 83), fill=WHITE, width=3.6,
        )
        d.curve((45, 80), (57, 78, 74, 78, 86, 81), width=2.1)
    elif mouth == "wide":
        d.shape(
            (39, 92), (40, 77, 49, 64, 64, 64), (80, 63, 90, 80, 91, 96),
            (92, 103, 81, 111, 65, 110), (49, 110, 37, 103, 39, 92),
        )
        d.shape(
            (51, 75), (57, 69, 70, 67, 78, 75), (75, 82, 55, 83, 51, 75), fill=WHITE,
        )
        d.shape(
            (49, 100), (55, 92, 72, 90, 81, 100), (76, 107, 57, 108, 49, 100), fill=TONGUE,
        )
    else:
        d.shape(
            (45, 84), (47, 74, 53, 67, 65, 67), (78, 66, 83, 77, 85, 89),
            (87, 101, 76, 104, 65, 104), (51, 104, 41, 98, 45, 84),
        )
        d.shape(
            (53, 76), (57, 71, 72, 69, 76, 75), (70, 82, 59, 82, 53, 76), fill=WHITE,
        )
        d.shape(
            (52, 96), (58, 89, 72, 88, 78, 96), (73, 102, 58, 102, 52, 96), fill=TONGUE,
        )
    d.line((27, 72), (23, 78), width=2.6)
    d.line((100, 73), (104, 79), width=2.6)


def _cry(d: _Decal, *, opened: bool = True) -> None:
    d.curve((33, 44), (40, 47, 49, 39, 53, 34), width=3.4)
    d.curve((76, 35), (79, 41, 89, 47, 96, 44), width=3.4)
    for x in (41, 86):
        d.shape(
            (x - 6, 57), (x - 3, 55, x + 3, 55, x + 6, 57),
            (x + 8, 68, x + 4, 79, x + 6, 88),
            (x + 8, 99, x - 9, 102, x - 8, 89),
            (x - 10, 78, x - 5, 68, x - 6, 57), fill=TEAR, width=2.3,
        )
        d.curve((x - 2, 70), (x - 3, 76, x - 5, 86, x - 4, 91), fill=TEAR_LIGHT, width=2)
        d.curve((x - 11, 58), (x - 6, 48, x + 5, 49, x + 11, 55), width=4)
    if opened:
        d.shape(
            (52, 85), (51, 76, 60, 68, 66, 70), (74, 71, 79, 80, 76, 90),
            (74, 100, 54, 100, 52, 85),
        )
        d.oval(64, 89, 7, 4.4, fill=TONGUE)
    else:
        d.curve((54, 84), (60, 76, 63, 79, 65, 80), (68, 81, 71, 77, 75, 83), width=3.6)


def _angry(d: _Decal, *, opened: bool = False) -> None:
    d.line((35, 42), (58, 53), width=5.1)
    d.line((92, 42), (70, 53), width=5.1)
    d.oval(49, 56, 4.4, 6.5)
    d.oval(80, 56, 4.4, 6.5)
    if opened:
        d.shape(
            (46, 80), (52, 69, 75, 66, 84, 77), (91, 92, 54, 97, 46, 80),
        )
        d.shape((53, 77), (60, 72, 74, 70, 80, 76), (73, 81, 59, 83, 53, 77), fill=WHITE)
    else:
        d.curve((47, 84), (55, 74, 72, 73, 81, 82), width=4.7)
    d.line((61, 42), (63, 46), width=2.2)
    d.line((67, 42), (66, 46), width=2.2)


def _furious(d: _Decal) -> None:
    d.shape(
        (30, 40), (40, 37, 53, 43, 60, 52), (51, 64, 34, 61, 30, 40),
        fill=WHITE, width=3.9,
    )
    d.shape(
        (98, 37), (87, 37, 76, 42, 69, 51), (78, 63, 96, 58, 98, 37),
        fill=WHITE, width=3.9,
    )
    d.curve((28, 38), (37, 35, 53, 44, 60, 52), width=5)
    d.curve((100, 35), (90, 33, 77, 42, 69, 51), width=5)
    d.oval(47, 53, 3, 3.7)
    d.oval(82, 51, 3, 3.7)
    d.shape(
        (40, 87), (41, 76, 52, 67, 65, 69), (78, 65, 90, 75, 91, 88),
        (90, 96, 84, 100, 80, 97), (71, 92, 57, 94, 49, 98),
        (43, 101, 38, 94, 40, 87), width=3.1,
    )
    d.shape(
        (45, 84), (49, 76, 58, 72, 65, 74), (73, 71, 83, 76, 86, 83),
        (76, 82, 57, 83, 45, 84), fill=WHITE,
    )
    d.shape((53, 94), (60, 87, 74, 86, 80, 93), (71, 92, 62, 92, 53, 94), fill=TONGUE)
    d.line((22, 56), (28, 63), width=2.7, fill=FLUSH)
    d.line((21, 66), (28, 70), width=2.7, fill=FLUSH)
    d.line((105, 55), (100, 63), width=2.7, fill=FLUSH)
    d.line((107, 65), (101, 69), width=2.7, fill=FLUSH)


def _nervous_sweat(d: _Decal, *, opened: bool = False) -> None:
    d.curve((33, 41), (40, 38, 49, 37, 55, 40), width=3.2)
    d.curve((68, 36), (75, 29, 82, 31, 87, 36), width=3.2)
    d.oval(45, 53, 9, 11, fill=WHITE, width=3)
    d.oval(76, 51, 10, 12, fill=WHITE, width=3)
    d.oval(48, 54, 3.3, 4.2)
    d.oval(79, 52, 3.3, 4.2)
    _drop(d, 98, 57, size=1.22)
    if opened:
        d.shape(
            (46, 79), (53, 73, 69, 71, 79, 75), (81, 88, 70, 94, 57, 89),
            (52, 87, 49, 84, 46, 79),
        )
        d.curve((53, 79), (61, 77, 70, 76, 76, 77), width=2.4, fill=WHITE)
    else:
        d.shape(
            (44, 80), (55, 74, 68, 76, 83, 69), (78, 83, 60, 91, 44, 80),
            fill=WHITE, width=3.4,
        )
        d.curve((49, 81), (58, 82, 69, 80, 76, 77), width=1.9)


def _evil_grin(d: _Decal) -> None:
    d.curve((32, 38), (41, 36, 52, 41, 58, 48), width=3.7)
    d.curve((72, 47), (77, 39, 90, 32, 97, 34), width=3.7)
    d.shape((36, 51), (45, 47, 54, 50, 59, 57), (51, 66, 40, 62, 36, 51))
    d.shape((72, 56), (77, 48, 89, 44, 95, 46), (93, 59, 83, 65, 72, 56))
    d.line((49, 53), (49, 57), width=1.8, fill=WHITE)
    d.line((83, 51), (83, 56), width=1.8, fill=WHITE)
    d.shape(
        (34, 71), (48, 82, 78, 78, 96, 66), (92, 86, 78, 97, 62, 96),
        (47, 96, 38, 87, 34, 71), fill=WHITE, width=3.7,
    )
    d.curve((40, 81), (51, 89, 77, 87, 91, 76), width=2.4)
    d.line((49, 79), (48, 85), width=2.1)
    d.line((63, 80), (63, 87), width=2.1)
    d.line((77, 77), (79, 83), width=2.1)
    d.curve((29, 74), (32, 70, 35, 67, 39, 67), width=2.7)
    d.curve((93, 63), (96, 63, 99, 65, 101, 69), width=2.7)


def _void_eyes(d: _Decal) -> None:
    d.shape(
        (29, 50), (32, 42, 46, 38, 55, 42), (65, 46, 64, 64, 57, 72),
        (51, 80, 37, 75, 32, 67), (28, 61, 27, 55, 29, 50),
    )
    d.shape(
        (70, 48), (78, 39, 94, 41, 100, 50), (105, 57, 97, 71, 91, 74),
        (83, 80, 73, 75, 70, 66), (67, 59, 66, 54, 70, 48),
    )
    d.curve((33, 42), (39, 35, 49, 33, 54, 35), width=2.3)
    d.curve((78, 35), (84, 33, 93, 34, 98, 41), width=2.3)
    d.curve((55, 89), (60, 86, 69, 86, 75, 89), width=3.6)


def _drool(d: _Decal, *, opened: bool = True) -> None:
    d.curve((34, 54), (37, 44, 51, 42, 57, 50), width=3.4)
    d.curve((72, 51), (75, 41, 90, 40, 95, 48), width=3.4)
    d.oval(51, 51, 3.4, 4.3)
    d.oval(89, 49, 3.4, 4.3)
    if opened:
        d.shape(
            (43, 74), (55, 78, 72, 76, 86, 67), (87, 85, 71, 96, 57, 88),
            (49, 86, 45, 80, 43, 74),
        )
        d.shape((52, 79), (61, 80, 76, 77, 81, 74), (77, 82, 61, 85, 52, 79), fill=WHITE)
    else:
        d.curve((43, 75), (53, 84, 75, 87, 86, 72), width=3.8)
    d.shape(
        (77, 82), (80, 79, 85, 79, 87, 82), (86, 89, 92, 96, 88, 102),
        (85, 107, 78, 105, 77, 99), (76, 95, 79, 88, 77, 82), fill=TEAR, width=2.4,
    )
    d.curve((82, 89), (82, 93, 80, 97, 82, 100), width=1.9, fill=TEAR_LIGHT)


def _chewing(d: _Decal, *, opened: bool = False) -> None:
    d.curve((36, 51), (41, 44, 50, 44, 56, 51), width=4)
    d.curve((72, 51), (76, 45, 86, 44, 92, 49), width=4)
    d.curve(
        (38, 64), (28, 66, 27, 82, 36, 89), (40, 93, 46, 93, 49, 91), width=3.5,
    )
    d.curve(
        (88, 60), (101, 62, 104, 75, 99, 84), (96, 89, 93, 91, 86, 92), width=3.5,
    )
    if opened:
        d.shape(
            (53, 77), (56, 71, 68, 67, 76, 72), (81, 79, 73, 88, 65, 88),
            (59, 88, 52, 83, 53, 77),
        )
        d.oval(67, 83, 5, 2.2, fill=TONGUE)
    else:
        d.curve((52, 79), (57, 75, 61, 83, 65, 81), (69, 79, 68, 74, 74, 75), width=4)
    d.line((42, 72), (39, 75), width=2.6, fill=FLUSH)
    d.line((89, 70), (93, 73), width=2.6, fill=FLUSH)


def _begging(d: _Decal, *, opened: bool = False) -> None:
    d.curve((33, 41), (41, 40, 48, 31, 53, 32), width=3.4)
    d.curve((75, 32), (81, 31, 88, 39, 95, 39), width=3.4)
    for x in (46, 83):
        d.oval(x, 57, 14, 15, fill=WHITE, width=3.5)
        d.oval(x + 1, 53, 9.6, 10.3)
        d.oval(x - 2, 49, 3.5, 3.5, fill=WHITE)
        d.oval(x + 6, 56, 1.6, 1.6, fill=WHITE)
        d.curve((x - 6, 68), (x - 2, 70, x + 3, 70, x + 7, 67), width=2.2, fill=TEAR)
    if opened:
        d.oval(65, 84, 7, 8)
        d.oval(65, 88, 3.3, 1.8, fill=TONGUE)
    else:
        d.curve((56, 85), (59, 79, 64, 77, 67, 81), (69, 84, 71, 85, 74, 83), width=3.5)
    d.line((36, 77), (40, 76), width=2.3, fill=FLUSH)
    d.line((88, 76), (92, 77), width=2.3, fill=FLUSH)


def _pain(d: _Decal) -> None:
    d.curve((31, 46), (40, 47, 47, 40, 54, 36), width=4.2)
    d.curve((71, 39), (77, 47, 85, 48, 95, 47), width=4.2)
    d.line((34, 52), (54, 56), (37, 63), width=4.3)
    d.curve((72, 60), (78, 54, 87, 51, 94, 56), width=4.7)
    d.curve((80, 62), (85, 59, 90, 59, 93, 60), width=2)
    d.shape(
        (40, 82), (45, 75, 52, 76, 59, 73), (70, 66, 80, 68, 85, 75),
        (88, 80, 86, 85, 81, 85), (70, 81, 61, 85, 53, 89),
        (46, 93, 36, 91, 40, 82), fill=WHITE, width=3.6,
    )
    d.curve((41, 86), (54, 85, 67, 74, 84, 78), width=2)
    d.line((28, 64), (32, 69), width=2.6, fill=FLUSH)
    d.line((94, 68), (100, 63), width=2.6, fill=FLUSH)


def _dizzy(d: _Decal) -> None:
    for x, y, direction in ((46, 54, 1), (83, 50, -1)):
        d.oval(x, y, 15, 16, fill=WHITE, width=3.1)
        spiral = []
        for step in range(81):
            t = step / 80
            angle = direction * tau * 1.5 * t
            spiral.append((x + 10 * t * cos(angle), y + 11 * t * sin(angle)))
        d.line(*spiral, width=2.8)
    d.curve((44, 80), (52, 73, 57, 76, 63, 81), (70, 88, 74, 88, 83, 80), width=4)
    d.curve((26, 43), (26, 38, 31, 32, 37, 30), width=2.5)
    d.curve((94, 72), (100, 69, 103, 64, 104, 59), width=2.5)


def _confused(d: _Decal) -> None:
    d.curve((31, 39), (37, 28, 48, 25, 57, 32), width=4.3)
    d.curve((72, 43), (80, 45, 88, 43, 93, 39), width=4.3)
    d.oval(46, 52, 11.5, 13.5, fill=WHITE, width=3)
    d.shape(
        (70, 51), (75, 50, 88, 49, 94, 48), (95, 65, 73, 69, 70, 51),
        fill=WHITE, width=3,
    )
    d.oval(49, 57, 3.3, 4.8)
    d.oval(82, 56, 3.3, 4)
    d.shape((56, 82), (62, 78, 70, 71, 76, 74), (82, 80, 77, 87, 70, 85),
            (64, 83, 61, 83, 56, 84))


def _proud(d: _Decal) -> None:
    d.curve((34, 40), (39, 35, 49, 34, 55, 37), width=3.3)
    d.curve((72, 36), (78, 31, 88, 31, 94, 34), width=3.3)
    d.curve((34, 51), (40, 60, 51, 60, 57, 51), width=4.3)
    d.curve((72, 49), (78, 57, 89, 56, 94, 46), width=4.3)
    d.curve((49, 73), (55, 83, 73, 84, 84, 69), width=4)
    d.curve((82, 69), (84, 67, 87, 67, 89, 69), width=2.2)
    for x, y in ((35, 69), (92, 65)):
        d.line((x, y), (x + 3, y - 4), width=2.3, fill=FLUSH)
        d.line((x + 6, y), (x + 9, y - 4), width=2.3, fill=FLUSH)


def _sleeping(d: _Decal) -> None:
    d.curve((36, 54), (40, 61, 53, 61, 57, 54), width=4.4)
    d.curve((71, 54), (75, 61, 88, 61, 92, 54), width=4.4)
    d.oval(60, 88, 4.4, 3.6)
    d.oval(77, 76, 9.5, 9.5, fill=TEAR, width=2.3)
    d.oval(74, 72, 2.8, 2.8, fill=TEAR_LIGHT)


def _laugh(d: _Decal) -> None:
    d.curve((36, 57), (40, 45, 53, 45, 57, 57), width=4.4)
    d.curve((71, 57), (75, 45, 88, 45, 92, 57), width=4.4)
    d.curve((34, 40), (40, 35, 50, 35, 56, 38), width=3)
    d.curve((72, 38), (78, 35, 88, 35, 94, 40), width=3)
    d.shape(
        (38, 70), (52, 73, 76, 73, 90, 70), (90, 90, 78, 104, 64, 104),
        (50, 104, 38, 90, 38, 70),
    )
    d.shape((43, 73), (55, 75, 73, 75, 85, 73), (83, 79, 45, 79, 43, 73), fill=WHITE)
    d.shape((50, 97), (56, 89, 72, 89, 78, 97), (72, 102, 56, 102, 50, 97), fill=TONGUE)
    _drop(d, 30, 66, size=0.7)
    _drop(d, 98, 66, size=0.7)


def _smirk(d: _Decal) -> None:
    d.curve((35, 44), (40, 43, 50, 43, 56, 45), width=3.3)
    d.curve((71, 39), (77, 31, 87, 31, 93, 37), width=3.3)
    d.shape((38, 54), (43, 50, 52, 50, 56, 54), (53, 60, 41, 60, 38, 54), fill=WHITE, width=3)
    d.oval(49, 55.5, 3, 3.4)
    d.oval(80, 53, 4.4, 6.6)
    d.curve((53, 82), (60, 83, 70, 82, 76, 79), (81, 77, 85, 73, 88, 69), width=4)
    d.curve((86, 66), (89, 67, 91, 70, 91, 74), width=2.6)


def _wink(d: _Decal) -> None:
    d.curve((34, 42), (40, 43, 49, 44, 56, 47), width=3.3)
    d.curve((70, 37), (76, 29, 86, 29, 93, 34), width=3.3)
    d.curve((37, 59), (41, 51, 52, 51, 57, 59), width=4.4)
    d.line((37, 59), (34, 62), width=2.4)
    d.oval(81, 52, 6.2, 8.4, fill=WHITE, width=3)
    d.oval(82.5, 53.5, 3.2, 4.4)
    d.oval(83.6, 51.6, 1, 1.2, fill=WHITE)
    d.curve((52, 81), (60, 84, 71, 83, 78, 78), (82, 75, 86, 71, 88, 66), width=4)
    d.curve((85, 63), (89, 64, 91, 67, 91, 71), width=2.6)
    d.line((40, 67), (46, 65), width=2.2, fill=FLUSH)


@dataclass(frozen=True)
class _Face:
    draw: Callable[[_Decal], None]
    mouth: str
    tags: tuple[str, ...]


_BASE_FACES = {
    "neutral": _Face(_neutral, "closed", ("rest", "calm")),
    "smile": _Face(_smile, "closed", ("happy", "relief")),
    "grin_smug": _Face(_grin_smug, "closed", ("smug", "triumph", "teeth")),
    "side_eye": _Face(_side_eye, "closed", ("side-glance", "skeptical")),
    "suspicious": _Face(_suspicious, "closed", ("suspicious", "investigating")),
    "shocked": _Face(_shocked, "open", ("surprise", "gasp")),
    "scream": _Face(_scream, "open", ("panic", "scream")),
    "cry": _Face(_cry, "open", ("sob", "tears")),
    "angry": _Face(_angry, "closed", ("anger", "stern")),
    "furious": _Face(_furious, "open", ("rage", "yell")),
    "nervous_sweat": _Face(_nervous_sweat, "closed", ("nervous", "guilt", "sweat")),
    "evil_grin": _Face(_evil_grin, "closed", ("mischief", "scheming", "teeth")),
    "void_eyes": _Face(_void_eyes, "closed", ("dread", "blank-stare")),
    "drool": _Face(_drool, "open", ("hunger", "drool")),
    "chewing": _Face(_chewing, "closed", ("eating", "puffed-cheeks")),
    "begging": _Face(_begging, "closed", ("pleading", "puppy-eyes")),
}

_VARIANTS: dict[str, tuple[str, str, Callable[[_Decal], None]]] = {
    "suspicious_open": ("suspicious", "open", lambda d: _suspicious(d, opened=True)),
    "scream_closed": ("scream", "closed", lambda d: _scream(d, mouth="closed")),
    "scream_open": ("scream", "open", lambda d: _scream(d, mouth="wide")),
    "cry_closed": ("cry", "closed", lambda d: _cry(d, opened=False)),
    "angry_open": ("angry", "open", lambda d: _angry(d, opened=True)),
    "nervous_sweat_open": ("nervous_sweat", "open", lambda d: _nervous_sweat(d, opened=True)),
    "drool_closed": ("drool", "closed", lambda d: _drool(d, opened=False)),
    "chewing_open": ("chewing", "open", lambda d: _chewing(d, opened=True)),
    "begging_open": ("begging", "open", lambda d: _begging(d, opened=True)),
}

_LONG_FACES = {
    "pain": _Face(_pain, "closed", ("wince", "clenched-teeth")),
    "dizzy": _Face(_dizzy, "closed", ("disoriented", "spiral-eyes")),
    "confused": _Face(_confused, "open", ("puzzled", "raised-brow")),
    "proud": _Face(_proud, "closed", ("pleased", "eyes-closed")),
    "sleeping": _Face(_sleeping, "closed", ("asleep", "snot-bubble")),
    "laugh": _Face(_laugh, "open", ("laughing", "tears-of-joy")),
    "smirk": _Face(_smirk, "closed", ("smug", "one-sided-smile")),
    "wink": _Face(_wink, "closed", ("wink", "sly", "one-sided-smile")),
}


_BLINKS = {"blink": _Face(_blink, "closed", ("blink", "eyes-closed"))}
_BLINK_OF = {"blink": "neutral"}


def _box(x0, y0, x1, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


_BLINK_EYES = {
    "smirk": (_box(36, 48, 58, 62), _box(72, 45.5, 88, 60.5)),
    "grin_smug": (_box(34, 47, 60, 67), _box(69, 41, 97, 64)),
    "nervous_sweat": (_box(35, 41, 55, 65), _box(65, 38, 87, 64)),
    "side_eye": (_box(34, 42, 64, 66), _box(67, 46, 95, 67)),
    "suspicious": (_box(67.5, 42, 98.5, 66),),
    "confused": (_box(33, 38, 60, 68), ((68, 48.5), (85, 47.5), (98, 45), (98, 71), (68, 71))),
    "evil_grin": (((34, 50), (45, 47.5), (55, 49), (61, 54), (61, 68), (34, 68)),
                  ((70, 57), (76, 49), (88, 45.5), (97, 45), (97, 67), (70, 67))),
    "begging": (_box(31, 42, 61, 73), _box(68, 42, 98, 73)),
}


def _ink_shapes(image: Image.Image, area: Image.Image) -> list[Image.Image]:
    marks = image.getchannel("A").point(lambda a: 255 if a else 0)
    shapes = []
    while True:
        seed = ImageChops.multiply(marks.point(lambda v: 255 if v == 255 else 0), area).getbbox()
        if seed is None:
            return shapes
        x0, y0, x1, _ = seed
        x = next(x for x in range(x0, x1) if marks.getpixel((x, y0)) == 255 and area.getpixel((x, y0)))
        ImageDraw.floodfill(marks, (x, y0), 128, thresh=0)
        shape = marks.point(lambda v: 255 if v == 128 else 0)
        marks.paste(0, mask=shape)
        shapes.append(shape)


def _closed_eyes(draw: Callable[[_Decal], None], areas) -> Callable[[_Decal], None]:
    def closed(d: _Decal) -> None:
        draw(d)
        for area in areas:
            region = Image.new("L", d.image.size)
            ImageDraw.Draw(region).polygon([d._point(p) for p in area], fill=255)
            for shape in _ink_shapes(d.image, region):
                inside = ImageChops.multiply(shape, region).histogram()[255]
                if inside * 2 >= shape.histogram()[255]:
                    d.image.paste((0, 0, 0, 0), mask=shape)
            xs, ys = [x for x, _ in area], [y for _, y in area]
            middle, left, right = (min(ys) + max(ys)) / 2, min(xs) + 3, max(xs) - 3
            span = right - left
            d.curve((left, middle), (left + span / 4, middle + 4, right - span / 4, middle + 4, right, middle),
                    width=3.8)
    return closed


def _save_png(img: Image.Image, path: Path) -> None:
    data = BytesIO()
    img.save(data, format="PNG")
    atomic_write(path, data.getvalue())


def _contact_sheet(decals: list[tuple[str, Image.Image]], *, on_head: bool) -> Image.Image:
    columns, margin, cell_w, cell_h = 5, 18, 160, 166
    rows = (len(decals) + columns - 1) // columns
    header = 52
    sheet = Image.new(
        "RGB", (columns * cell_w + 2 * margin, header + rows * cell_h + margin), "#20242c",
    )
    draw = ImageDraw.Draw(sheet)
    title = "FACE DECALS / 128 PX HEAD PROOF" if on_head else "FACE DECALS / TRANSPARENCY PROOF"
    draw.text((margin + 16, 25), title, font=ImageFont.load_default(size=17), fill="#f8f9fc")
    label_font = ImageFont.load_default(size=14)
    for i, (key, decal) in enumerate(decals):
        row, column = divmod(i, columns)
        x = margin + column * cell_w + (cell_w - HEAD_PX) // 2
        y = header + row * cell_h
        tile = Image.new("RGBA", (HEAD_PX, HEAD_PX), YELLOW if on_head else "#e8eaf0")
        if not on_head:
            tile_draw = ImageDraw.Draw(tile)
            for tile_y in range(0, HEAD_PX, 16):
                for tile_x in range((tile_y // 16 % 2) * 16, HEAD_PX, 32):
                    tile_draw.rectangle((tile_x, tile_y, tile_x + 15, tile_y + 15), fill="#d6d9e3")
        tile.alpha_composite(decal.resize((HEAD_PX, HEAD_PX), Image.Resampling.LANCZOS))
        sheet.paste(tile, (x, y))
        draw.text(
            (x + HEAD_PX // 2, y + HEAD_PX + 15), key,
            font=label_font, fill="#f8f9fc", anchor="mm",
        )
    return sheet


def write_library(output: Path) -> Path:
    """Write the decals, two contact sheets and manifest. Return the manifest path."""
    faces = {key: _BASE_FACES[key] for key in FACE_KEYS_EP1}
    for key, (base, mouth, draw) in _VARIANTS.items():
        faces[key] = _Face(draw, mouth, faces[base].tags)
    faces.update(_LONG_FACES)
    faces.update(_BLINKS)
    blink_of = dict(_BLINK_OF)
    for key, areas in _BLINK_EYES.items():
        faces[f"{key}_blink"] = _Face(_closed_eyes(faces[key].draw, areas), faces[key].mouth, ("blink", "eyes-closed"))
        blink_of[f"{key}_blink"] = key

    entries = []
    decals = []
    for key, face in faces.items():
        canvas = _Decal()
        face.draw(canvas)
        decal = canvas.render()
        file = f"{key}.png"
        entry = {
            "key": key, "file": file, "tags": list(face.tags),
            "mouth": face.mouth, "source": "own, code-drawn",
        }
        if key in _VARIANTS:
            entry["variant_of"] = _VARIANTS[key][0]
        if key in blink_of:
            entry["blink_of"] = blink_of[key]
        entries.append(entry)
        decals.append((key, decal))
        _save_png(decal, output / file)

    _save_png(_contact_sheet(decals, on_head=False), output / "contact-sheet.png")
    _save_png(_contact_sheet(decals, on_head=True), output / "contact-sheet-yellow-128.png")
    manifest = output / "manifest.json"
    payload = {"schema": "cf-rbx-faces/1", "faces": entries}
    atomic_write(manifest, (json.dumps(payload, indent=2) + "\n").encode("utf-8"))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=series_root() / "faces",
        help="Face library directory (defaults to the Roblox family channel's faces folder)",
    )
    args = parser.parse_args()
    print(write_library(args.output.expanduser()))


if __name__ == "__main__":
    main()
