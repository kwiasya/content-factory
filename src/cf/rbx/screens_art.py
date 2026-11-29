"""Original in-world stills for the family home's TV, phone, easel and game case.

The lbf-long-02 stills (grades, WiFi, Mom's ETA, Dad's video, fishing, cartoons, credits) use icons
and numbers only: no words.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
import json
from math import cos, sin, tau
import random

from PIL import Image, ImageColor, ImageDraw, ImageFont

from cf.rbx import series_root
from cf.rbx.episode import REPO_ROOT

_FORMATS = REPO_ROOT / "formats"
_SHORT = json.loads((_FORMATS / "roblox-family/style.json").read_text())
_LONG = json.loads((_FORMATS / "roblox-family-long/style.json").read_text())
_COLOR = _SHORT["color"]
INK = _COLOR["phone_body"]
WHITE = _COLOR["text"]
GOLD = _COLOR["time_card_fill"]
CREAM = _COLOR["time_card_shadow"]
NAVY = _COLOR["phone_text"]
ICE = _COLOR["phone_screen_top"]
MINT = "#65efd1"
TEAL = "#237f91"
CORAL = "#ff785c"
TV = (1280, 720)
PHONE = (630, 1368)
EASEL = (1100, 840)
COVER = (720, 900)


@cache
def font(size: int, role: str = "card") -> ImageFont.FreeTypeFont:
    """Load the series font at the requested pixel size using the role's weight."""
    spec = _LONG["fonts"][role]
    path = series_root() / "assembler" / spec["file"]
    face = ImageFont.truetype(str(path), size)
    face.set_variation_by_axes([spec["weight"], 100])
    return face


def _text(draw, xy, value, size, fill=WHITE, anchor="lm", role="card"):
    draw.text(xy, value, fill=fill, font=font(size, role), anchor=anchor)


def _gradient(size, top, bottom):
    tile = Image.new("RGB", (1, 2))
    tile.putdata([ImageColor.getrgb(top), ImageColor.getrgb(bottom)])
    return tile.resize(size, Image.Resampling.BILINEAR)


def _sky(draw):
    """A block-built waterfront with an illuminated arch bridge in silhouette."""
    rng = random.Random(37)
    for _ in range(84):
        x, y = rng.randrange(1280), rng.randrange(192)
        r = rng.choice((1, 1, 2))
        draw.rectangle((x, y, x + r, y + r), fill="#a5c6d4")
    draw.ellipse((926, 64, 1008, 146), fill=CREAM)
    for side, face, roof, window, base, low, high in (
        ("far", "#42677b", "#7892a0", "#abbbaf", 317, 25, 110),
        ("near", "#223e57", "#476278", "#f5bd77", 348, 35, 150),
    ):
        x = -30
        while x < 1280:
            w = rng.randrange(24, 65)
            y = base - rng.randrange(low, high)
            draw.rectangle((x, y, x + w, base), fill=face)
            draw.polygon([(x, y), (x + 8, y - 6), (x + w + 7, y - 6), (x + w, y)], fill=roof)
            draw.rectangle((x + w - 7, y, x + w, base), fill=roof)
            if side == "near":
                for row in range(y + 12, base, 18):
                    for col in range(x + 7, x + w - 10, 12):
                        if rng.random() < 0.42:
                            draw.rectangle((col, row, col + 4, row + 5), fill=window)
            x += w + rng.randrange(4, 17)
    draw.rectangle((0, 279, 1280, 285), fill="#63979a")
    for x in range(-20, 1280, 86):
        draw.line([(x, 279), (x + 43, 251), (x + 86, 279)], fill="#739898", width=4)
        draw.line((x, 284, x, 326), fill="#436778", width=6)


def _track(bend, travel, stripe_y=None):
    """Project the track markings at even intervals in world depth as the cars advance."""
    im = Image.new("RGB", TV)
    im.paste(_gradient((TV[0], 307), "#15253e", "#a58486"))
    d = ImageDraw.Draw(im)
    _sky(d)
    horizon = 306
    d.rectangle((0, horizon, 1280, 720), fill="#335364")
    rng = random.Random(76)
    for _ in range(160):
        x, y = rng.randrange(1280), rng.randrange(horizon + 2, 589)
        width = (y - horizon) * 0.16 + rng.randrange(4, 23)
        d.line((x, y, x + width, y), fill=rng.choice(("#466576", "#506e77", "#678283")), width=2)

    def point(y, lane):
        depth = (y - horizon) / (720 - horizon)
        return (640 + bend * (1 - depth) ** 2 + lane * (15 + depth * 784), y)

    def strip(y1, y2, lo, hi, fill):
        ys = [y1 + (y2 - y1) * i / 22 for i in range(23)]
        d.polygon([point(y, lo) for y in ys] + [point(y, hi) for y in reversed(ys)], fill=fill)

    strip(horizon, 720, -1.03, 1.03, "#1d3142")
    strip(horizon, 720, -0.95, 0.95, "#435566")
    strip(horizon, 720, -0.88, 0.88, "#394957")
    for segment in range(44, -2, -1):
        z = segment + 2.75 - travel % 2
        y1 = min(740, horizon + 835 / max(z, 0.1))
        y2 = min(740, horizon + 835 / max(z + 0.78, 0.1))
        if y1 == y2:
            continue
        for side in (-1, 1):
            curb = MINT if segment % 2 else "#a9bbc3"
            strip(y2, y1, side * 0.94, side, curb)
            if segment % 2 == 0:
                strip(y2, y1, side * 0.325, side * 0.339, "#cad8db")
                x, y = point(y2, side * 1.06)
                h = (y - horizon) * 0.42
                d.line((x, y, x, y - h), fill=NAVY, width=max(2, round(h * 0.09)))
                d.line((x, y - h, x - side * h * 0.34, y - h), fill=CREAM, width=max(2, round(h * 0.07)))
    if stripe_y is not None:
        for i in range(20):
            lo, hi = -0.95 + i * 0.095, -0.95 + (i + 1) * 0.095
            for row in (0, 1):
                strip(stripe_y + row * 9, stripe_y + (row + 1) * 9, lo, hi, WHITE if (i + row) % 2 else INK)
    return im


def _car(draw, x, y, scale, player, steer=0):
    """Rear three-quarter coupe. The local origin is its rear axle on the road."""
    main, shade, lite = (GOLD, "#c78118", CREAM) if player else (CORAL, "#ab454a", "#ffba96")

    def coords(points):
        return [(x + (dx - steer * dy) * scale, y + dy * scale) for dx, dy in points]

    def panel(points, paint):
        draw.polygon(coords(points), fill=paint)

    draw.ellipse((x - 107 * scale, y - 17 * scale, x + 105 * scale, y + 9 * scale), fill="#253645")
    for dx in (-89, 65):
        panel([(dx, -41), (dx + 24, -41), (dx + 24, -1), (dx, -1)], INK)
    panel(
        [
            (-94, -49),
            (-73, -77),
            (-39, -91),
            (43, -91),
            (75, -76),
            (95, -49),
            (91, -16),
            (75, -7),
            (-77, -7),
            (-94, -17),
        ],
        shade,
    )
    panel([(-94, -49), (-68, -76), (-49, -99), (42, -99), (71, -76), (95, -49), (73, -32), (-74, -32)], main)
    panel([(-65, -64), (-43, -91), (38, -91), (64, -64)], NAVY)
    panel([(-55, -67), (-40, -86), (8, -86), (-15, -67)], "#668a99")
    panel([(-20, -98), (-12, -104), (34, -104), (43, -98)], lite)
    panel([(-84, -48), (-70, -59), (71, -59), (85, -49), (74, -42), (-73, -42)], lite)
    panel([(-84, -34), (84, -34), (77, -15), (-77, -15)], INK)
    for dx in (-76, 44):
        panel(
            [(dx, -31), (dx + 34, -31), (dx + 29, -23), (dx + 2, -23)], "#fff2b0" if not player else "#ff735d"
        )
    panel([(-15, -26), (16, -26), (13, -19), (-13, -19)], "#c8d5d8")
    for dx in (-56, 47):
        panel([(dx, -53), (dx + 8, -53), (dx + 8, -44), (dx, -44)], INK)
    panel([(-84, -62), (80, -62), (85, -56), (-87, -56)], NAVY)
    panel([(-84, -63), (80, -63), (82, -60), (-85, -60)], lite)


@dataclass(frozen=True)
class _Race:
    """Each car tuple gives rear-axle x and y, scale and steering skew.

    The states cover the grid and CPU departure (7.11), launch (7.14),
    inside pass (7.15–16), turn and tie (7.17–19), and finish (7.25).
    """

    bend: int
    travel: float
    player: tuple[int, int, float, float]
    cpu: tuple[int, int, float, float]
    speed: int
    line: int | None = None


_RACE = (
    _Race(0, 0, (477, 627, 1.25, 0), (801, 627, 1.25, 0), 0, 550),
    _Race(0, 0, (477, 627, 1.25, 0), (735, 479, 0.66, 0), 0, 550),
    _Race(0, 0, (477, 627, 1.25, 0), (694, 400, 0.42, 0), 0, 550),
    _Race(-45, 0.8, (485, 590, 1.2, -0.13), (658, 416, 0.50, -0.12), 48, 685),
    _Race(-170, 1.4, (498, 558, 1.12, -0.19), (681, 582, 1.15, -0.22), 102),
    _Race(-260, 0.6, (688, 600, 1.24, -0.38), (418, 566, 1.05, -0.36), 96),
    _Race(-200, 1.3, (688, 603, 1.23, -0.25), (441, 470, 0.67, -0.26), 94),
    _Race(180, 0.7, (551, 584, 1.17, 0.28), (769, 482, 0.72, 0.3), 116),
    _Race(250, 1.5, (533, 569, 1.1, 0.36), (797, 556, 1.06, 0.32), 128),
    _Race(32, 0.4, (501, 563, 1.12, 0.09), (770, 563, 1.12, 0.09), 134, 410),
    _Race(12, 1.2, (502, 563, 1.12, 0.06), (779, 568, 1.14, 0.04), 139, 458),
    _Race(0, 0.7, (503, 525, 1.04, -0.04), (792, 598, 1.21, 0), 148, 487),
)


def _race_view(state):
    im = _track(state.bend, state.travel, state.line)
    d = ImageDraw.Draw(im)
    cars = sorted([(state.player, True), (state.cpu, False)], key=lambda item: item[0][1])
    for (x, y, scale, steer), player in cars:
        _car(d, x, y, scale, player, steer)
        cy = y - 129 * scale
        color = GOLD if player else CORAL
        width = 40 * scale
        d.rounded_rectangle(
            (x - width, cy - 16 * scale, x + width, cy + 16 * scale), radius=6 * scale, fill=INK
        )
        d.polygon(
            [(x - 6 * scale, cy + 16 * scale), (x + 6 * scale, cy + 16 * scale), (x, cy + 22 * scale)],
            fill=color,
        )
        _text(d, (x, cy), "P1" if player else "CPU", max(13, round(21 * scale)), color, "mm")
    return im


def _hud(d, speed):
    d.polygon([(36, 32), (300, 32), (284, 104), (36, 104)], fill=INK)
    d.rectangle((36, 32, 46, 104), fill=GOLD)
    _text(d, (60, 64), "GTI VI", 42)
    d.polygon([(1042, 32), (1244, 32), (1244, 104), (1025, 104)], fill=INK)
    _text(d, (1133, 65), str(speed), 43, GOLD, "rm")
    _text(d, (1144, 68), "KM/H", 32, WHITE, role="title")


def _menu(ready):
    im = _track(183, 0.5)
    d = ImageDraw.Draw(im)
    _car(d, 962, 638, 2.35, True, 0.28)
    d.polygon([(0, 0), (738, 0), (525, 720), (0, 720)], fill=INK)
    d.polygon([(724, 0), (737, 0), (524, 720), (511, 720)], fill=MINT)
    _text(d, (64, 158), "GTI VI" if ready else "NIGHT RUN", 41, MINT)
    if ready:
        _text(d, (61, 277), "NIGHT", 119)
        _text(d, (61, 390), "RUN", 119)
    else:
        _text(d, (56, 314), "GTI VI", 150)
    d.polygon([(67, 495), (468, 495), (452, 580), (67, 580)], fill=GOLD)
    _text(d, (91, 533), "RACE READY" if ready else "PRESS START", 45, INK)
    return im


def _sleep():
    im = Image.new("RGB", TV, "#132334")
    d = ImageDraw.Draw(im)
    _car(d, 875, 559, 2.4, True)
    for x in (716, 1007):
        d.line((x, 491, x + 45, 497), fill=INK, width=12)
    for x, y, sz in [(888, 285, 37), (948, 238, 56), (1033, 165, 82)]:
        _text(d, (x, y), "Z", sz, "#97b9c8")
    _text(d, (72, 275), "GTI VI", 39, "#83a3b6")
    _text(d, (65, 383), "SLEEP", 126, ICE)
    return Image.blend(im, Image.new("RGB", TV, "#152436"), 0.20)


def _connect():
    im = Image.new("RGB", TV, NAVY)
    d = ImageDraw.Draw(im)
    _text(d, (68, 125), "GTI VI", 44, MINT)
    _text(d, (63, 302), "CONNECT", 99)
    _text(d, (63, 414), "CONTROLLER", 91)
    d.rounded_rectangle((831, 239, 1164, 414), radius=23, fill=INK, outline=GOLD, width=16)
    d.rounded_rectangle((1165, 284, 1195, 367), radius=9, fill=GOLD)
    _text(d, (997, 484), "0%", 61, GOLD, "mm")
    return im


def _lights(key):
    im = _race_view(_RACE[0])
    d = ImageDraw.Draw(im)
    go = key == "go"
    d.rounded_rectangle((338, 66, 942, 240), radius=42, fill=INK, outline="#718793", width=5)
    for idx, x in enumerate((470, 640, 810)):
        active = go or idx < 4 - int(key)
        color = (MINT if go else CORAL) if active else "#374858"
        d.ellipse((x - 62, 91, x + 62, 215), fill=color, outline="#526675", width=5)
        if active:
            d.arc((x - 49, 104, x + 49, 202), 205, 283, fill=WHITE, width=4)
    d.rounded_rectangle((500, 243, 780, 357), radius=20, fill=INK)
    _text(d, (640, 288), "GO" if go else key, 92, MINT if go else WHITE, "mm")
    _text(d, (40, 58), "GTI VI", 38)
    return im


def _score(win):
    im = _race_view(_RACE[-1] if win else _RACE[-3])
    d = ImageDraw.Draw(im)
    d.polygon([(322, 24), (977, 24), (935, 253), (281, 253)], fill=INK)
    d.polygon([(320, 25), (340, 25), (302, 252), (282, 252)], fill=GOLD)
    _text(d, (40, 58), "GTI VI", 38)
    _text(d, (640, 69), "WIN" if win else "FINAL LAP", 51, GOLD if win else MINT, "mm")
    _text(d, (640, 166), "2–1" if win else "1–1", 124, WHITE, "mm")
    _text(d, (396, 165), "P1", 35, GOLD)
    _text(d, (865, 165), "CPU", 35, CORAL, "rm")
    return im


def _phone_ui():
    im = Image.new("RGBA", PHONE)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((37, 52, 211, 111), radius=29, fill=INK)
    d.ellipse((54, 70, 79, 95), fill=CORAL)
    _text(d, (95, 79), "CAM", 28)
    for x, y, sx, sy in [(163, 519, 1, 1), (467, 519, -1, 1), (163, 819, 1, -1), (467, 819, -1, -1)]:
        d.line([(x + sx * 43, y), (x, y), (x, y + sy * 43)], fill=GOLD, width=6)
    d.rounded_rectangle((274, 1122, 356, 1172), radius=25, fill=INK)
    _text(d, (315, 1144), "1×", 26, WHITE, "mm")
    d.ellipse((266, 1197, 364, 1295), outline=WHITE, width=6)
    d.ellipse((277, 1208, 353, 1284), fill=WHITE)
    d.rounded_rectangle((221, 1332, 409, 1342), radius=5, fill=WHITE)
    return im


def _pad(d, cx, cy, scale, back=False):
    def poly(points, color):
        d.polygon([(cx + x * scale, cy + y * scale) for x, y in points], fill=color)

    poly(
        [
            (-64, -20),
            (-48, -31),
            (46, -31),
            (62, -20),
            (73, 26),
            (62, 42),
            (48, 39),
            (30, 19),
            (-27, 19),
            (-48, 38),
            (-65, 40),
            (-73, 25),
        ],
        INK,
    )
    poly(
        [
            (-58, -17),
            (-43, -26),
            (42, -26),
            (57, -17),
            (66, 24),
            (58, 31),
            (35, 10),
            (-33, 10),
            (-57, 31),
            (-66, 24),
        ],
        "#e4e7e3",
    )
    if not back:
        poly([(-24, -22), (23, -22), (16, -4), (-17, -4)], "#78879a")
        for x in (-23, 23):
            d.ellipse((cx + (x - 7) * scale, cy, cx + (x + 7) * scale, cy + 13 * scale), fill=INK)


def _hall():
    """Lil's low doorframe view, with the RC bed and Dad blocking the passage."""
    im = _gradient(PHONE, "#d4ba97", "#f3dbc0")
    d = ImageDraw.Draw(im)
    d.polygon([(0, 0), (165, 0), (222, 750), (0, 1010)], fill="#84a59e")
    d.polygon([(630, 0), (448, 0), (372, 750), (630, 1030)], fill="#adc4b2")
    d.polygon([(0, 1010), (220, 716), (380, 716), (630, 1030), (630, 1368), (0, 1368)], fill="#cba37d")
    for x in range(-600, 1400, 148):
        d.line((308 + (x - 308) * 0.10, 732, x, 1368), fill="#b89070", width=3)
    for y in (765, 806, 868, 962, 1104, 1295):
        d.line((0, y, 630, y + 7), fill="#b58c6b", width=4)
    d.polygon([(468, 115), (630, 0), (630, 981), (408, 767)], fill="#e1cfb5")
    d.polygon([(497, 174), (630, 78), (630, 907), (447, 756)], fill="#719397")
    d.polygon([(0, 0), (94, 0), (130, 1368), (0, 1368)], fill="#9e6850")
    d.polygon([(79, 0), (98, 0), (136, 1368), (113, 1368)], fill="#efc795")
    d.polygon([(152, 0), (511, 0), (488, 468), (186, 477)], fill="#80825d")
    for x, y in ((161, 74), (352, 39), (265, 236), (414, 318), (182, 370)):
        d.polygon(
            [(x, y), (x + 42, y - 8), (x + 70, y + 9), (x + 54, y + 31), (x + 8, y + 25)], fill="#606c50"
        )
    for x, offset in ((177, 20), (355, -13)):
        d.polygon([(x, 442), (x + 138, 445), (x + 121 + offset, 803), (x + offset, 807)], fill="#706f66")
        d.polygon(
            [(x + 105, 450), (x + 137, 445), (x + 121 + offset, 803), (x + 92 + offset, 803)], fill="#545851"
        )
        d.polygon(
            [
                (x + offset - 12, 776),
                (x + offset + 115, 776),
                (x + offset + 121, 835),
                (x + offset + 98, 850),
                (x + offset - 17, 844),
            ],
            fill="#393c39",
        )
        d.line((x + offset - 12, 830, x + offset + 102, 834), fill="#555951", width=8)
    d.ellipse((133, 945, 560, 1052), fill="#a78065")
    for x, y in ((200, 847), (454, 862), (145, 938), (412, 958)):
        d.rounded_rectangle((x, y, x + 72, y + 79), radius=19, fill=INK)
        d.rounded_rectangle((x + 44, y + 15, x + 62, y + 61), radius=8, fill="#59616a")
    d.polygon(
        [(154, 937), (214, 840), (384, 814), (502, 889), (476, 976), (421, 1012), (180, 983)], fill="#5b8a45"
    )
    d.polygon([(184, 932), (223, 846), (381, 824), (488, 889), (420, 963)], fill="#a3db57")
    d.polygon([(256, 864), (289, 786), (383, 783), (445, 848), (416, 877)], fill="#91c856")
    d.polygon([(281, 851), (302, 799), (372, 797), (410, 842)], fill="#4a737a")
    d.polygon([(191, 926), (245, 866), (406, 884), (386, 954)], fill="#384641")
    _pad(d, 296, 899, 0.72)
    d.polygon([(174, 946), (417, 970), (408, 991), (188, 973)], fill=NAVY)
    for x, y in ((195, 947), (368, 963)):
        d.rectangle((x, y, x + 28, y + 11), fill=CORAL)
    overlay = _phone_ui()
    im.paste(overlay, mask=overlay.getchannel("A"))
    return im


def _eye():
    im = Image.new("RGB", PHONE, "#f4d49a")
    d = ImageDraw.Draw(im)
    d.polygon(
        [
            (0, 0),
            (630, 0),
            (630, 151),
            (568, 228),
            (542, 178),
            (463, 300),
            (451, 193),
            (335, 246),
            (347, 143),
            (153, 265),
            (171, 179),
            (0, 291),
        ],
        fill="#51362e",
    )
    for x in (-32, 148, 326, 512):
        d.polygon([(x, 0), (x + 98, 0), (x + 70, 71), (x - 46, 156), (x + 10, 62)], fill="#80533a")
    d.polygon(
        [
            (-20, 482),
            (105, 392),
            (296, 339),
            (489, 358),
            (648, 432),
            (640, 481),
            (461, 423),
            (294, 413),
            (127, 447),
            (-12, 524),
        ],
        fill="#422e29",
    )
    d.ellipse((-86, 453, 710, 1125), fill="#342a2a")
    d.ellipse((-65, 478, 690, 1100), fill="#fff8e7")
    d.ellipse((54, 499, 599, 1074), fill="#40312f")
    d.ellipse((77, 522, 574, 1051), fill="#875332")
    d.ellipse((114, 558, 545, 1026), fill="#ae7543")
    d.ellipse((134, 565, 540, 1002), fill=INK)
    d.ellipse((168, 592, 276, 703), fill=WHITE)
    d.polygon([(348, 887), (379, 877), (394, 904), (361, 918)], fill="#edcda6")
    d.arc((-54, 650, 668, 1176), 30, 147, fill="#d09b72", width=15)
    overlay = _phone_ui()
    im.paste(overlay, mask=overlay.getchannel("A"))
    return im


def _brush(d, points, color, width, seed):
    """A mostly loaded brush with a few dry bristles at its edges."""
    rng = random.Random(seed)
    d.line(points, fill=color, width=width, joint="curve")
    for x, y in points:
        r = width / 2
        d.ellipse((x - r, y - r, x + r, y + r), fill=color)
    for _ in range(8):
        dx, dy = rng.uniform(-0.55, 0.55) * width, rng.uniform(-0.55, 0.55) * width
        path = [(x + dx + rng.uniform(-3, 3), y + dy + rng.uniform(-3, 3)) for x, y in points]
        d.line(path, fill=color, width=rng.randrange(1, 4))


def _easel(stage):
    im = Image.new("RGB", EASEL, "#f6e7c6")
    d = ImageDraw.Draw(im)
    rng = random.Random(32)
    for _ in range(11000):
        x, y = rng.randrange(1100), rng.randrange(840)
        d.line((x, y, x + rng.randrange(1, 9), y), fill=rng.choice(("#f1e0bc", "#fff1d7", "#eedbbb")))
    for i in range(9):
        y = 636 + 9 * i
        _brush(d, [(92 + i * 2, y), (300, y - 14), (650, y + 2), (986 - i * 6, y - 19)], "#dac69f", 9, i)
    bx = (219, 278, 316, 316)[stage - 1]
    for x, y, s, lil in [(bx, 287, 1, False), (858, 411, 0.72, True)]:
        shirt = "#d6a32c" if lil else "#394453"
        trouser = "#d9a733" if lil else "#6e85a0"
        hair = "#b35932" if lil else "#644533"

        def stroke(path, color, width):
            pts = [(x + px * s, y + py * s) for px, py in path]
            _brush(d, pts, color, round(width * s), 12)

        stroke([(-3, 205), (-21, 263), (-51, 337)], trouser, 22)
        stroke([(3, 207), (24, 265), (54, 335)], trouser, 22)
        stroke([(-53, 338), (-77, 338)], shirt, 17)
        stroke([(54, 337), (81, 338)], shirt, 17)
        stroke([(0, 58), (0, 203)], shirt, 31)
        stroke([(-3, 89), (-68, 112), (-78, 60)], shirt, 18)
        if lil:
            stroke([(0, 87), (-35, 14), (-76, -80)], shirt, 18)
        else:
            reach = (89, 176, 485, 485)[stage - 1]
            tip_y = (12, 33, 58, 58)[stage - 1]
            stroke([(0, 86), (reach * 0.55, 93), (reach, tip_y)], shirt, 19)
        d.rounded_rectangle(
            (x - 48 * s, y - 50 * s, x + 48 * s, y + 49 * s),
            radius=16 * s,
            fill="#f0c48a",
            outline=hair,
            width=4,
        )
        for j in range(5):
            xx = -47 + j * 18
            stroke([(xx, -32), (xx + 12, -52), (xx + 27, -41), (xx + 19, -20 + j % 2 * 8)], hair, 12)
        for xx in (-18, 18):
            stroke([(xx, 1), (xx + 4, -3), (xx + 9, 0)], INK, 4)
        stroke([(-14, 18), (-4, 24), (12, 22), (22, 14)], INK, 4)
    if stage < 4:
        _pad(d, 806, 345, 0.63)
    else:
        d.ellipse((585, 636, 821, 725), fill="#99674c")
        for x, y, color in ((628, 666, CORAL), (676, 665, MINT), (755, 668, GOLD)):
            d.ellipse((x - 27, y - 16, x + 32, y + 25), fill=color)
        _pad(d, 709, 663, 0.68, back=True)
    return im


def _cover():
    im = _gradient(COVER, "#15324c", "#467780")
    d = ImageDraw.Draw(im)
    d.ellipse((269, 254, 662, 647), fill=MINT)
    for i in range(9):
        x = -228 + 116 * i
        d.polygon([(x, 659), (x + 58, 659), (x + 330, 469), (x + 298, 469)], fill=TEAL)
    d.polygon([(0, 770), (720, 441), (720, 644), (0, 900)], fill=INK)
    d.polygon([(0, 798), (720, 468), (720, 480), (0, 815)], fill=GOLD)
    _car(d, 357, 670, 2.9, True, 0.60)
    _text(d, (41, 113), "GTI VI", 146)
    _text(d, (48, 225), "NIGHT RUN", 57, MINT)
    for row in range(2):
        for i in range(8):
            x, y = 455 + i * 40, 839 - row * 17 - i * 8
            d.polygon(
                [(x, y), (x + 40, y - 8), (x + 40, y + 9), (x, y + 17)], fill=CREAM if (row + i) % 2 else NAVY
            )
    return im


SKIN = "#efbf8e"
SCREEN_INK = "#130f11"
RED = "#e8333a"
GREEN = "#2fd17a"
_PEOPLE = {
    "lil": {"shirt": "#ffd21f", "hair": "#cc5017", "shade": "#65210c"},
    "big": {"shirt": "#1c1f26", "hair": "#604129", "shade": "#25180f"},
    "mom": {"shirt": "#2fbf71", "hair": "#d8452a", "shade": "#8a2414"},
}


def _avatar(d, cx, cy, r, who):
    """A round profile icon: shirt-coloured disc, blocky skin head, the role's hair and a plain smile."""
    look = _PEOPLE[who]
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=look["shirt"], outline=WHITE, width=max(3, r // 14))
    h = r * 0.56
    top = cy - h * 0.95
    d.rounded_rectangle((cx - h, top, cx + h, top + 2 * h), radius=h * 0.28, fill=SKIN)
    if who == "mom":
        d.ellipse((cx - h * 0.45, top - h * 0.85, cx + h * 0.45, top + h * 0.05), fill=look["hair"])
        d.ellipse((cx - h * 0.2, top - h * 0.6, cx + h * 0.05, top - h * 0.35), fill=look["shade"])
        d.rounded_rectangle((cx - h * 1.08, top - h * 0.18, cx + h * 1.08, top + h * 0.42),
                            radius=h * 0.3, fill=look["hair"])
        d.rectangle((cx - h * 1.08, top + h * 0.2, cx - h * 0.82, top + h * 1.15), fill=look["hair"])
        d.rectangle((cx + h * 0.82, top + h * 0.2, cx + h * 1.08, top + h * 1.15), fill=look["hair"])
    elif who == "big":
        d.rounded_rectangle((cx - h * 1.1, top - h * 0.25, cx + h * 1.1, top + h * 0.35),
                            radius=h * 0.25, fill=look["hair"])
        d.polygon([(cx - h * 1.1, top + h * 0.2), (cx + h * 0.5, top + h * 0.2), (cx - h * 0.2, top + h * 0.62),
                   (cx - h * 1.1, top + h * 0.75)], fill=look["hair"])
        for i in range(4):
            x = cx - h * 0.8 + i * h * 0.5
            d.line((x, top - h * 0.15, x + h * 0.25, top + h * 0.3), fill=look["shade"], width=max(2, r // 20))
    else:
        d.rounded_rectangle((cx - h * 1.12, top - h * 0.32, cx + h * 1.12, top + h * 0.3),
                            radius=h * 0.2, fill=look["hair"])
        for i in range(7):
            x = cx - h * 1.12 + i * h * 0.37
            d.polygon([(x, top + h * 0.2), (x + h * 0.37, top + h * 0.2), (x + h * 0.18, top + h * 0.62)],
                      fill=look["hair"])
            d.line((x + h * 0.1, top - h * 0.25, x + h * 0.2, top + h * 0.35), fill=look["shade"],
                   width=max(2, r // 22))
    for ex in (-0.38, 0.38):
        d.ellipse((cx + (ex - 0.09) * h, cy - 0.1 * h, cx + (ex + 0.09) * h, cy + 0.2 * h), fill=SCREEN_INK)
    d.arc((cx - 0.38 * h, cy - 0.05 * h, cx + 0.38 * h, cy + 0.6 * h), 25, 155, fill=SCREEN_INK,
          width=max(3, r // 18))


def _status_bar(d, light=False):
    ink = SCREEN_INK if light else WHITE
    d.rounded_rectangle((235, 22, 395, 66), radius=22, fill=SCREEN_INK)
    for i in range(4):
        d.rectangle((44 + i * 14, 52 - i * 7, 53 + i * 14, 58), fill=ink)
    d.rounded_rectangle((520, 36, 572, 58), radius=6, outline=ink, width=3)
    d.rectangle((526, 42, 560, 52), fill=ink)
    d.rectangle((574, 42, 578, 52), fill=ink)


def _wifi(d, cx, cy, size, fill, rings=4, faded=None):
    """A WiFi fan whose dot sits at (cx, cy); ``rings`` of the arcs are drawn in ``fill``, the rest faded."""
    d.ellipse((cx - size * 0.11, cy - size * 0.11, cx + size * 0.11, cy + size * 0.11), fill=fill)
    for i in range(1, 4):
        r = size * (0.12 + i * 0.29)
        colour = fill if i < rings else (faded or fill)
        d.arc((cx - r, cy - r, cx + r, cy + r), 225, 315, fill=colour, width=round(size * 0.15))


def _grade(who):
    im = _gradient(PHONE, "#eef3ff", "#cfdcf5")
    d = ImageDraw.Draw(im)
    _status_bar(d, light=True)
    d.rounded_rectangle((60, 150, 570, 270), radius=34, fill=WHITE)
    d.rounded_rectangle((84, 170, 164, 250), radius=20, fill=NAVY)
    d.polygon([(124, 182), (156, 198), (124, 214), (92, 198)], fill=GOLD)
    d.rectangle((108, 205, 140, 226), fill=GOLD)
    d.line((150, 200, 150, 226), fill=GOLD, width=5)
    d.ellipse((520, 164, 556, 200), fill=RED)
    for i, w in enumerate((300, 220)):
        d.rounded_rectangle((190, 186 + i * 36, 190 + w, 204 + i * 36), radius=9, fill="#c3cde0")
    d.rounded_rectangle((60, 320, 570, 1200), radius=48, fill=WHITE)
    _avatar(d, 315, 470, 110, who)
    d.ellipse((165, 640, 465, 940), fill="#ffe3e3", outline=RED, width=18)
    _text(d, (315, 795), "F", 250, RED, "mm")
    for i in range(3):
        d.rounded_rectangle((150, 1000 + i * 52, 480 - i * 60, 1026 + i * 52), radius=13, fill="#dde3ee")
    return im


def _video_dim():
    im = _gradient(PHONE, "#1b2433", "#0b0f16")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((40, 330, 590, 650), radius=24, fill="#202b3c")
    d.rectangle((70, 1180, 560, 1192), fill="#3d4a5e")
    d.rectangle((70, 1180, 210, 1192), fill=RED)
    d.ellipse((198, 1172, 222, 1196), fill=WHITE)
    return im, d


def _spinner():
    im, d = _video_dim()
    _status_bar(d)
    _wifi(d, 120, 58, 34, "#5b667a")
    cx, cy, r = 315, 490, 92
    for i in range(12):
        a = i * tau / 12
        shade = round(70 + 185 * i / 11)
        d.line((cx + r * 0.55 * cos(a), cy + r * 0.55 * sin(a), cx + r * cos(a), cy + r * sin(a)),
               fill=(shade, shade, shade), width=18)
    return im


def _no_wifi():
    im = _gradient(PHONE, "#2a2f3a", "#14171d")
    d = ImageDraw.Draw(im)
    _status_bar(d)
    _wifi(d, 315, 760, 400, "#8a93a3")
    d.line((140, 420, 490, 800), fill=RED, width=44)
    d.ellipse((118, 398, 162, 442), fill=RED)
    d.ellipse((468, 778, 512, 822), fill=RED)
    d.ellipse((255, 900, 375, 1020), fill=RED)
    d.rounded_rectangle((304, 922, 326, 975), radius=10, fill=WHITE)
    d.ellipse((303, 982, 327, 1006), fill=WHITE)
    return im


def _wifi_full():
    im = _gradient(PHONE, "#13c36b", "#0a7f4c")
    d = ImageDraw.Draw(im)
    _status_bar(d)
    for r, alpha in ((360, "#2bd986"), (290, "#45e399")):
        d.ellipse((315 - r, 640 - r, 315 + r, 640 + r), fill=alpha)
    _wifi(d, 315, 800, 400, WHITE)
    d.ellipse((380, 860, 520, 1000), fill=WHITE)
    d.line([(410, 930), (440, 962), (492, 892)], fill=GREEN, width=20, joint="curve")
    for x, y in ((120, 300), (510, 260), (90, 1000), (560, 1120), (220, 1180)):
        d.polygon([(x, y - 26), (x + 8, y - 8), (x + 26, y), (x + 8, y + 8), (x, y + 26), (x - 8, y + 8),
                   (x - 26, y), (x - 8, y - 8)], fill="#e6ffe9")
    return im


def _car_icon(d, x, y, s, paint):
    d.rounded_rectangle((x - 60 * s, y - 34 * s, x + 60 * s, y + 4 * s), radius=12 * s, fill=paint)
    d.polygon([(x - 34 * s, y - 34 * s), (x - 20 * s, y - 62 * s), (x + 24 * s, y - 62 * s), (x + 40 * s, y - 34 * s)],
              fill=paint)
    d.polygon([(x - 26 * s, y - 36 * s), (x - 16 * s, y - 55 * s), (x + 1 * s, y - 55 * s), (x + 1 * s, y - 36 * s)],
              fill=ICE)
    d.polygon([(x + 7 * s, y - 36 * s), (x + 7 * s, y - 55 * s), (x + 21 * s, y - 55 * s), (x + 32 * s, y - 36 * s)],
              fill=ICE)
    for wx in (-34, 34):
        d.ellipse((x + (wx - 16) * s, y - 14 * s, x + (wx + 16) * s, y + 18 * s), fill=SCREEN_INK)
        d.ellipse((x + (wx - 7) * s, y - 5 * s, x + (wx + 7) * s, y + 9 * s), fill="#b9c3cf")
    d.rectangle((x + 52 * s, y - 26 * s, x + 60 * s, y - 16 * s), fill="#fff2b0")


def _eta(value, urgent):
    im = Image.new("RGB", PHONE, "#e9efe4")
    d = ImageDraw.Draw(im)
    for x in range(-40, 700, 150):
        d.line((x, 0, x + 120, 1368), fill="#ffffff", width=30)
    for y in range(60, 1368, 170):
        d.line((0, y, 630, y - 60), fill="#ffffff", width=26)
    d.rounded_rectangle((420, 120, 590, 300), radius=20, fill="#bfe0b0")
    d.rounded_rectangle((30, 700, 200, 900), radius=20, fill="#bfe0b0")
    route = [(110, 1130), (190, 980), (300, 900), (360, 720), (470, 560), (500, 420)]
    d.line(route, fill="#3f7fe8", width=26, joint="curve")
    hx, hy = 500, 380
    d.polygon([(hx - 46, hy), (hx, hy - 44), (hx + 46, hy)], fill=CORAL)
    d.rectangle((hx - 36, hy, hx + 36, hy + 52), fill=WHITE, outline=CORAL, width=6)
    d.rectangle((hx - 10, hy + 20, hx + 10, hy + 52), fill=CORAL)
    cx, cy = route[3] if urgent else route[1]
    _car_icon(d, cx, cy + 20, 1.1, "#3f7fe8")
    _status_bar(d, light=True)
    d.rounded_rectangle((40, 1060, 590, 1300), radius=46, fill=SCREEN_INK)
    _avatar(d, 140, 1180, 82, "mom")
    d.ellipse((168, 1200, 252, 1284), fill=WHITE)
    _car_icon(d, 210, 1252, 0.5, "#3f7fe8")
    _text(d, (566, 1180), value, 118, RED if urgent else GOLD, "rm")
    return im


def _rec_ui(d):
    for x, y, sx, sy in [(60, 160, 1, 1), (570, 160, -1, 1), (60, 1100, 1, -1), (570, 1100, -1, -1)]:
        d.line([(x + sx * 60, y), (x, y), (x, y + sy * 60)], fill=WHITE, width=7)
    d.ellipse((66, 84, 104, 122), fill=RED)
    d.ellipse((266, 1197, 364, 1295), outline=WHITE, width=6)
    d.rounded_rectangle((293, 1224, 337, 1268), radius=8, fill=RED)


def _dad_video():
    """Dad's phone filming Lil flopped on the living-room floor, alone, fake-crying."""
    im = _gradient(PHONE, "#f2d2a8", "#e3b98c")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 630, 560), fill="#9ec7c9")
    d.rectangle((0, 540, 630, 580), fill="#f4ead8")
    d.rounded_rectangle((30, 300, 600, 560), radius=30, fill="#5470a8")
    d.rounded_rectangle((70, 250, 560, 420), radius=34, fill="#6a87c2")
    d.polygon([(0, 580), (630, 580), (630, 1368), (0, 1368)], fill="#c98e5a")
    for y in (640, 720, 830, 980, 1170):
        d.line((0, y, 630, y), fill="#b47a49", width=5)
    look = _PEOPLE["lil"]
    y = 860
    d.rounded_rectangle((150, y - 40, 400, y + 40), radius=12, fill=look["shirt"])
    d.rectangle((395, y - 36, 560, y - 6), fill="#e8c22a")
    d.rectangle((395, y + 6, 560, y + 36), fill="#e8c22a")
    d.rounded_rectangle((548, y - 40, 590, y - 2), radius=8, fill="#f0a23a")
    d.rounded_rectangle((548, y + 2, 590, y + 40), radius=8, fill="#f0a23a")
    d.rectangle((190, y - 92, 240, y - 40), fill=SKIN)
    d.rectangle((300, y + 40, 350, y + 96), fill=SKIN)
    d.rounded_rectangle((40, y - 62, 160, y + 62), radius=26, fill=SKIN)
    d.rounded_rectangle((22, y - 72, 70, y + 72), radius=16, fill=look["hair"])
    for i in range(5):
        d.line((22, y - 60 + i * 28, 62, y - 50 + i * 28), fill=look["shade"], width=5)
    d.arc((92, y - 30, 140, y + 30), 120, 240, fill=SCREEN_INK, width=7)
    for ex in (-28, 28):
        d.line((118, y + ex - 12, 128, y + ex + 12), fill=SCREEN_INK, width=7)
        d.ellipse((96, y + ex - 4, 112, y + ex + 30), fill="#71d6ff")
    d.ellipse((60, y + 80, 200, y + 110), fill="#71d6ff")
    _rec_ui(d)
    return im


def _fishing():
    im = _gradient(TV, "#8fd3ff", "#e9f6ff")
    d = ImageDraw.Draw(im)
    d.polygon([(0, 330), (220, 240), (420, 320), (640, 210), (900, 310), (1100, 250), (1280, 320), (1280, 380),
               (0, 380)], fill="#5a8f6a")
    d.polygon([(0, 360), (300, 300), (700, 350), (1000, 300), (1280, 350), (1280, 390), (0, 390)], fill="#3f7350")
    d.rectangle((0, 380, 1280, 720), fill="#2c74b8")
    for y in range(400, 720, 34):
        for x in range((y * 7) % 90, 1280, 180):
            d.line((x, y, x + 60, y), fill="#4f94d0", width=4)
    d.polygon([(360, 520), (780, 520), (730, 590), (410, 590)], fill="#8a4b2a")
    d.rectangle((360, 508, 780, 524), fill="#b26a3d")
    d.rectangle((520, 410, 590, 510), fill="#3d6b3d")
    d.rounded_rectangle((515, 340, 595, 415), radius=10, fill=SKIN)
    d.rectangle((500, 330, 610, 350), fill="#f0a23a")
    d.rectangle((525, 300, 585, 335), fill="#f0a23a")
    d.line((590, 440, 900, 230), fill="#3a2a1a", width=8)
    d.line((900, 230, 980, 560), fill="#f5f5f5", width=2)
    d.ellipse((968, 548, 992, 572), fill=RED)
    d.arc((1010, 420, 1170, 560), 200, 340, fill="#d8e3ea", width=4)
    d.polygon([(1080, 450), (1140, 430), (1170, 455), (1140, 478), (1080, 470), (1060, 485), (1062, 440)],
              fill="#b9c8d2")
    d.ellipse((1146, 446, 1156, 456), fill=SCREEN_INK)
    for x, y in ((1050, 560), (1180, 548), (1110, 575)):
        d.ellipse((x - 14, y - 8, x + 14, y + 8), fill="#d6efff")
    d.ellipse((1110, 30, 1250, 110), fill=SCREEN_INK)
    d.polygon([(1140, 70), (1185, 48), (1215, 70), (1185, 92)], fill="#71d6ff")
    d.polygon([(1140, 70), (1122, 54), (1122, 86)], fill="#71d6ff")
    return im


def _cartoons():
    im = _gradient(TV, "#59c3ff", "#bdf0ff")
    d = ImageDraw.Draw(im)
    for i, colour in enumerate(("#ff4d5e", "#ff9f1c", "#ffe14d", "#46d36b", "#3f8cff", "#9b5cff")):
        r = 520 - i * 34
        d.arc((640 - r, 640 - r, 640 + r, 640 + r), 180, 360, fill=colour, width=36)
    d.ellipse((-200, 520, 700, 980), fill="#5fd35a")
    d.ellipse((520, 560, 1500, 1000), fill="#45b84a")
    d.ellipse((60, 60, 220, 220), fill="#ffd93b")
    for i in range(10):
        a = i * tau / 10
        d.line((140 + 100 * cos(a), 140 + 100 * sin(a), 140 + 130 * cos(a), 140 + 130 * sin(a)),
               fill="#ffd93b", width=12)
    for ex in (112, 168):
        d.ellipse((ex - 10, 112, ex + 10, 136), fill=SCREEN_INK)
    d.arc((100, 120, 180, 190), 20, 160, fill=SCREEN_INK, width=7)
    bx, by = 760, 470
    d.ellipse((bx - 120, by - 130, bx + 120, by + 110), fill="#ff6fb5")
    for ex in (-48, 48):
        d.ellipse((bx + ex - 38, by - 80, bx + ex + 38, by), fill=WHITE)
        d.ellipse((bx + ex - 14, by - 56, bx + ex + 16, by - 18), fill=SCREEN_INK)
    d.chord((bx - 60, by - 20, bx + 60, by + 70), 0, 180, fill="#7a1840")
    d.rectangle((bx - 70, by + 100, bx - 30, by + 150), fill="#ff6fb5")
    d.rectangle((bx + 30, by + 100, bx + 70, by + 150), fill="#ff6fb5")
    for x, y in ((420, 330), (1080, 260), (980, 120), (300, 420)):
        d.polygon([(x, y - 30), (x + 10, y - 10), (x + 30, y), (x + 10, y + 10), (x, y + 30), (x - 10, y + 10),
                   (x - 30, y), (x - 10, y - 10)], fill=WHITE)
    return im


def _credits():
    im = Image.new("RGB", TV, "#06070a")
    d = ImageDraw.Draw(im)
    rng = random.Random(11)
    y = 70
    while y < 650:
        if rng.random() < 0.16:
            y += 34
            continue
        left, right = rng.randrange(90, 260), rng.randrange(110, 300)
        d.rounded_rectangle((620 - left, y, 620, y + 12), radius=6, fill="#8a8f99")
        d.rounded_rectangle((660, y, 660 + right, y + 12), radius=6, fill="#e6e8ec")
        y += 30
    fade = _gradient((1280, 720), "#000000", "#000000")
    mask = Image.new("L", (1, 6))
    mask.putdata([255, 0, 0, 0, 0, 255])
    return Image.composite(fade, im, mask.resize(TV, Image.Resampling.BILINEAR))


SCREEN_SIZES = {
    **dict.fromkeys(
        (
            "tv_start",
            "tv_sleep",
            "tv_race_ready",
            "tv_connect",
            "tv_lights_3",
            "tv_lights_2",
            "tv_lights_1",
            "tv_lights_go",
        ),
        TV,
    ),
    **dict.fromkeys((f"tv_race_{n:02d}" for n in range(1, len(_RACE) + 1)), TV),
    **dict.fromkeys(("tv_score_1_1", "tv_score_2_1_win"), TV),
    **dict.fromkeys(("phone_cam_ui", "phone_hall", "phone_eye"), PHONE),
    **dict.fromkeys(("phone_grade_f_lil", "phone_grade_f_big", "phone_wifi_spinner", "phone_no_wifi",
                     "phone_wifi_full", "phone_mom_eta_5_00", "phone_mom_eta_0_30", "phone_dad_video"), PHONE),
    **dict.fromkeys(("tv_fishing", "tv_cartoons", "tv_credits"), TV),
    **dict.fromkeys((f"easel_{n}" for n in range(1, 5)), EASEL),
    "cover_gti_vi": COVER,
}


def draw_screen(screen_id: str) -> Image.Image:
    """Draw a fresh native-size PNG surface. The bare camera UI has straight alpha."""
    if screen_id not in SCREEN_SIZES:
        raise KeyError(screen_id)
    if screen_id in ("tv_start", "tv_race_ready"):
        return _menu(screen_id == "tv_race_ready")
    if screen_id.startswith("tv_lights_"):
        return _lights(screen_id.removeprefix("tv_lights_"))
    if screen_id.startswith("tv_race_"):
        state = _RACE[int(screen_id.removeprefix("tv_race_")) - 1]
        im = _race_view(state)
        _hud(ImageDraw.Draw(im), state.speed)
        return im
    if screen_id.startswith("tv_score_"):
        return _score(screen_id == "tv_score_2_1_win")
    if screen_id.startswith("phone_grade_f_"):
        return _grade(screen_id.removeprefix("phone_grade_f_"))
    if screen_id.startswith("phone_mom_eta_"):
        urgent = screen_id == "phone_mom_eta_0_30"
        return _eta("0:30" if urgent else "5:00", urgent)
    if screen_id.startswith("easel_"):
        return _easel(int(screen_id[-1]))
    return {
        "tv_sleep": _sleep,
        "tv_connect": _connect,
        "phone_eye": _eye,
        "phone_cam_ui": _phone_ui,
        "phone_hall": _hall,
        "cover_gti_vi": _cover,
        "phone_wifi_spinner": _spinner,
        "phone_no_wifi": _no_wifi,
        "phone_wifi_full": _wifi_full,
        "phone_dad_video": _dad_video,
        "tv_fishing": _fishing,
        "tv_cartoons": _cartoons,
        "tv_credits": _credits,
    }[screen_id]()
