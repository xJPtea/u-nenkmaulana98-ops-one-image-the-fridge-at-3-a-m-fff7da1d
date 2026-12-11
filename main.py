# SPDX-License-Identifier: MIT
"""One Image: The Fridge at 3 A.M.

Pure-stdlib program: draws one 1024x1024 PNG with a hand-written pixel
buffer, shape primitives and PNG encoder (zlib + struct). No Pillow, no
fonts, no network. Deterministic.

Scene: a giant pink cake on the top fridge shelf is missing one wedge
and trying to look innocent, while the missing slice -- sunglasses on,
suitcase in hand -- tiptoes away below, caught in the milk-carton
guard's flashlight beam. A crumb trail connects the gap to the slice.
"""

import math
import os
import struct
import zlib

W = 1024          # logical canvas; output is W x W
S = 2             # supersample factor for anti-aliased edges
AW = W * S        # actual buffer width/height

# palette
NAVY = (10, 18, 43)
INK = (16, 26, 54)
ROOM_TOP = (3, 6, 20)
ROOM_BOT = (13, 24, 54)
FRAME = (38, 56, 92)
FRAME_HI = (84, 116, 162)
WALL_L = (120, 186, 196)
WALL_R = (96, 164, 180)
BACK_TOP = (224, 248, 240)
BACK_BOT = (168, 219, 222)
FLOOR = (128, 190, 198)
SHELF = (150, 214, 218)
SHELF_HI = (235, 255, 250)
PINK = (244, 96, 150)
PINK_D = (214, 62, 118)
PINK_L = (255, 168, 200)
CREAM = (255, 243, 222)
SPONGE = (250, 205, 105)
CHOCO = (120, 66, 42)
CHERRY = (216, 32, 64)
WHITE = (255, 255, 255)
MILK_BLUE = (52, 116, 205)
MILK_L = (150, 200, 245)
BEAM = (255, 236, 150)
PICKLE = (86, 168, 76)
PICKLE_D = (52, 122, 54)
GLASS = (205, 238, 238)
SUIT = (150, 92, 52)
SUIT_D = (104, 60, 32)
BLACK = (12, 14, 24)
SWEAT = (110, 200, 250)
CRUMB = (232, 176, 92)


def blend(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(AW * AW * 3)

    def span(self, y, x0, x1, color):
        if y < 0 or y >= AW:
            return
        x0 = max(0, x0)
        x1 = min(AW - 1, x1)
        if x1 < x0:
            return
        i = (y * AW + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    def span_alpha(self, y, x0, x1, color, alpha):
        if y < 0 or y >= AW:
            return
        x0 = max(0, x0)
        x1 = min(AW - 1, x1)
        buf = self.buf
        ia = 1.0 - alpha
        r, g, b = color
        for x in range(x0, x1 + 1):
            i = (y * AW + x) * 3
            buf[i] = int(buf[i] * ia + r * alpha)
            buf[i + 1] = int(buf[i + 1] * ia + g * alpha)
            buf[i + 2] = int(buf[i + 2] * ia + b * alpha)

    def rect(self, x, y, w, h, color):
        x0, y0 = int(x * S), int(y * S)
        x1, y1 = int((x + w) * S) - 1, int((y + h) * S) - 1
        for yy in range(y0, y1 + 1):
            self.span(yy, x0, x1, color)

    def vgrad(self, x, y, w, h, top, bot):
        for row in range(int(h)):
            t = row / max(1, h - 1)
            self.rect(x, y + row, w, 1, blend(top, bot, t))

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, int(cx - dx), int(cx + dx), color)

    def ellipse_alpha(self, cx, cy, rx, ry, color, alpha):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span_alpha(yy, int(cx - dx), int(cx + dx), color, alpha)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color, alpha=None):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            yc = yy + 0.5
            nodes = []
            for i in range(len(p)):
                x0, y0 = p[i]
                x1, y1 = p[(i + 1) % len(p)]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    nodes.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                if alpha is None:
                    self.span(yy, int(nodes[i]), int(nodes[i + 1]), color)
                else:
                    self.span_alpha(yy, int(nodes[i]), int(nodes[i + 1]),
                                    color, alpha)

    def line(self, x0, y0, x1, y1, width, color):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                        width / 2, color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color)

    def arc(self, cx, cy, r, a0, a1, width, color):
        """Thick arc; angles in degrees, 0 = +x, positive = clockwise (y down)."""
        steps = max(8, int(abs(a1 - a0) / 3))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polyline(pts, width, color)

    def rounded_rect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def sector(self, cx, cy, r, a0, a1, color):
        pts = [(cx, cy)]
        steps = max(8, int(abs(a1 - a0) / 3))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polygon(pts, color)


def draw():
    c = Canvas()

    # ---- dark room + a few stars in the corners (night) ----
    c.vgrad(0, 0, W, W, ROOM_TOP, ROOM_BOT)
    for sx, sy, sr in ((30, 60, 3), (52, 150, 2), (24, 300, 2), (990, 90, 3),
                       (968, 210, 2), (996, 420, 2), (36, 760, 2), (984, 820, 3)):
        c.circle(sx, sy, sr, (190, 214, 255))

    # ---- fridge shell ----
    c.rounded_rect(58, 30, 908, 964, 52, FRAME)
    c.rounded_rect(58, 30, 908, 964, 52, FRAME)  # base
    c.rounded_rect(88, 60, 848, 904, 40, (24, 40, 72))
    # interior: back wall gradient, side walls, ceiling, floor
    c.vgrad(168, 138, 688, 764, BACK_TOP, BACK_BOT)
    c.polygon([(96, 68), (168, 138), (168, 902), (96, 956)], WALL_L)
    c.polygon([(928, 68), (856, 138), (856, 902), (928, 956)], WALL_R)
    c.polygon([(96, 68), (928, 68), (856, 138), (168, 138)], (196, 232, 230))
    c.polygon([(96, 956), (168, 902), (856, 902), (928, 956)], FLOOR)
    # frame highlight + door handle hint on the right edge
    c.line(58 + 30, 60, 58 + 30, 940, 6, FRAME_HI)
    c.rounded_rect(938, 330, 16, 220, 8, FRAME_HI)
    # vent slits + temperature dial on the back wall
    for i in range(4):
        c.rounded_rect(196, 168 + i * 18, 74, 8, 4, (140, 196, 202))
    c.circle(232, 286, 24, WHITE)
    c.circle(232, 286, 24, WHITE)
    c.arc(232, 286, 24, 0, 360, 5, (120, 170, 182))
    c.line(232, 286, 246, 272, 6, PINK_D)

    # ---- bulb glow (top, right of the cake) ----
    c.ellipse_alpha(672, 168, 210, 130, BEAM, 0.20)
    c.ellipse_alpha(672, 168, 120, 76, BEAM, 0.25)
    c.polygon([(640, 138), (704, 138), (830, 520), (520, 520)], BEAM, alpha=0.13)
    c.rect(652, 128, 40, 22, INK)                 # bulb socket
    c.ellipse(672, 176, 37, 44, (255, 248, 205))  # bulb
    c.ellipse(662, 160, 11, 15, WHITE)

    # ---- clock showing 3:00 ----
    c.circle(792, 222, 50, INK)
    c.circle(792, 222, 44, WHITE)
    for k in range(12):
        a = math.radians(k * 30)
        c.line(792 + 34 * math.cos(a), 222 + 34 * math.sin(a),
               792 + 40 * math.cos(a), 222 + 40 * math.sin(a), 4, INK)
    c.line(792, 222, 792, 192, 7, INK)   # minute hand up
    c.line(792, 222, 820, 222, 9, INK)   # hour hand at 3
    c.circle(792, 222, 6, PINK_D)

    # ---- shelf under the cake ----
    c.rect(150, 502, 724, 16, SHELF)
    c.rect(150, 502, 724, 5, SHELF_HI)
    c.polygon([(150, 518), (874, 518), (856, 548), (168, 548)], (110, 176, 188))

    # ---- pickle jar: silent witness on the top shelf ----
    c.ellipse(772, 506, 78, 12, (90, 150, 164))
    c.rounded_rect(706, 348, 132, 156, 18, GLASS)
    for px, ph in ((734, 118), (772, 134), (810, 112)):
        c.ellipse(px, 504 - ph / 2, 19, ph / 2, PICKLE)
        c.ellipse(px - 6, 504 - ph / 2, 7, ph / 2 - 8, PICKLE_D)
        for by in range(int(504 - ph + 16), 492, 26):
            c.circle(px + 8, by, 3, (170, 220, 140))
    c.rect(716, 360, 14, 128, (240, 255, 255))  # glass sheen
    c.rounded_rect(698, 318, 148, 36, 10, CHERRY)
    c.rect(698, 338, 148, 6, (160, 20, 48))
    # pickle eyes peeking left, toward the cake
    for ex in (756, 788):
        c.ellipse(ex, 410, 11, 14, WHITE)
        c.circle(ex - 4, 414, 5, BLACK)

    # ---- THE CAKE (focal point) ----
    cx, cy, r = 408, 318, 186
    c.ellipse(cx, 508, 238, 26, (90, 150, 164))       # plate shadow
    c.ellipse(cx, 500, 238, 26, WHITE)                # plate
    c.ellipse(cx, 496, 196, 19, (214, 240, 240))
    c.circle(cx, cy, r + 7, INK)                      # outline
    c.circle(cx, cy, r, PINK)
    # layer rings (skipping the missing wedge, 18..78 degrees)
    c.arc(cx, cy, 138, 82, 372, 15, CHOCO)
    c.arc(cx, cy, 138, 82, 372, 6, CREAM)
    # icing drips along the top
    for deg in range(195, 346, 17):
        a = math.radians(deg)
        dx, dy = cx + (r - 16) * math.cos(a), cy + (r - 16) * math.sin(a)
        c.ellipse(dx, dy + 12, 21, 30, PINK_L)
    c.arc(cx, cy, r - 14, 192, 348, 30, PINK_L)
    # cherry on top
    c.arc(322, 128, 34, 250, 330, 7, CHOCO)
    c.circle(318, 150, 30, INK)
    c.circle(318, 150, 26, CHERRY)
    c.ellipse(308, 140, 9, 12, (255, 150, 160))
    c.ellipse(352, 122, 24, 11, PICKLE)
    # missing wedge: cut out to the back-wall colour, sponge cut faces
    c.sector(cx, cy, r + 10, 18, 78, (196, 233, 230))
    for deg in (18, 78):
        a = math.radians(deg)
        ex, ey = cx + r * math.cos(a), cy + r * math.sin(a)
        c.line(cx, cy, ex, ey, 20, SPONGE)
        c.line(cx, cy, ex, ey, 7, CREAM)
        c.circle(ex, ey, 13, SPONGE)
    c.circle(cx, cy, 15, SPONGE)
    # guilty face: eyes darting down-right toward the escapee
    for ex in (338, 448):
        c.ellipse(ex, 282, 36, 45, WHITE)
        c.ellipse(ex, 282, 36, 45, WHITE)
        c.arc(ex, 282, 40, 200, 340, 6, INK)
        c.circle(ex + 16, 300, 14, BLACK)
        c.circle(ex + 21, 294, 5, WHITE)
    c.arc(338, 222, 34, 205, 300, 9, INK)   # raised brows
    c.arc(448, 222, 34, 240, 335, 9, INK)
    # wavy "who, me?" mouth
    pts = [(296 + i * 8, 392 + (9 if i % 2 else -9)) for i in range(12)]
    c.polyline(pts, 9, INK)
    c.ellipse(292, 356, 26, 15, PINK_L)     # cheeks
    c.ellipse(536, 300, 22, 13, PINK_L)
    # sweat drop flying off
    c.polygon([(606, 196), (586, 238), (626, 238)], SWEAT)
    c.circle(606, 240, 21, SWEAT)
    c.ellipse(598, 232, 6, 9, WHITE)

    # ---- crumb trail: gap -> shelf edge -> down to the slice ----
    crumbs = [(566, 486, 9), (612, 496, 8), (660, 492, 7), (676, 530, 8),
              (648, 576, 7), (618, 622, 8), (592, 664, 7)]
    for px, py, pr in crumbs:
        c.circle(px, py, pr, CRUMB)
        c.circle(px - pr // 3, py - pr // 3, max(2, pr // 3), SPONGE)

    # ---- flashlight beam (before the slice so it lands behind it) ----
    c.polygon([(404, 688), (404, 754), (820, 880), (756, 596)], BEAM, alpha=0.42)
    c.ellipse_alpha(782, 736, 92, 138, BEAM, 0.32)

    # ---- milk-carton guard, bottom left ----
    c.ellipse(262, 902, 104, 16, (90, 150, 164))
    c.rounded_rect(186, 636, 152, 262, 14, INK)
    c.rounded_rect(193, 643, 138, 248, 10, WHITE)
    c.polygon([(193, 643), (262, 576), (331, 643)], MILK_BLUE)   # gable roof
    c.polygon([(262, 576), (331, 643), (262, 643)], (38, 92, 172))
    c.rect(244, 560, 36, 22, CHERRY)                              # cap
    c.rect(193, 760, 138, 66, MILK_BLUE)                          # label band
    c.circle(262, 793, 24, WHITE)
    c.ellipse(262, 793, 13, 17, MILK_L)
    # stern guard face, eyes locked right on the slice
    for ex in (232, 292):
        c.ellipse(ex, 700, 24, 29, WHITE)
        c.arc(ex, 700, 26, 180, 360, 6, INK)
        c.circle(ex + 11, 706, 13, BLACK)
        c.circle(ex + 15, 701, 4, WHITE)
    c.line(208, 664, 254, 678, 10, INK)   # angled brows
    c.line(316, 664, 270, 678, 10, INK)
    c.line(240, 742, 286, 742, 8, INK)   # flat mouth
    # arm + flashlight
    c.line(326, 770, 378, 726, 20, WHITE)
    c.line(326, 770, 378, 726, 20, WHITE)
    c.arc(326, 770, 12, 0, 360, 5, INK)
    c.polygon([(364, 696), (406, 688), (406, 754), (364, 746)], INK)
    c.ellipse(406, 721, 12, 33, (255, 244, 180))
    c.circle(372, 756, 13, WHITE)         # hand

    # ---- THE ESCAPING SLICE ----
    # legs first (behind body), mid-run
    c.line(648, 812, 596, 866, 21, INK)
    c.ellipse(574, 872, 34, 15, CHERRY)   # back shoe
    c.line(716, 826, 762, 878, 21, INK)
    c.ellipse(788, 886, 36, 15, CHERRY)   # front shoe
    c.ellipse(690, 902, 130, 15, (90, 150, 164))
    # wedge body: apex left, frosting arc right
    apex = (545, 692)
    arc_pts = []
    for deg in range(-52, 53, 4):
        a = math.radians(deg)
        arc_pts.append((545 + 238 * math.cos(a), 692 + 238 * math.sin(a)))
    c.polygon([apex] + arc_pts, SPONGE)
    # layer stripes following the arc
    for rr, col, wd in ((210, CHOCO, 13), (182, CREAM, 12), (154, PINK, 12),
                        (126, CHOCO, 10)):
        pts = []
        for deg in range(-50, 51, 4):
            a = math.radians(deg)
            pts.append((545 + rr * math.cos(a), 692 + rr * math.sin(a)))
        c.polyline(pts, wd, col)
    # pink frosting on the curved edge + drips
    c.polyline(arc_pts, 34, PINK)
    for deg in range(-44, 45, 16):
        a = math.radians(deg)
        c.circle(545 + 224 * math.cos(a), 692 + 224 * math.sin(a), 15, PINK_L)
    # outlines along the two cut edges
    c.line(apex[0], apex[1], arc_pts[0][0], arc_pts[0][1], 9, INK)
    c.line(apex[0], apex[1], arc_pts[-1][0], arc_pts[-1][1], 9, INK)
    c.circle(apex[0], apex[1], 8, INK)
    # sunglasses
    c.line(600, 650, 545, 680, 10, BLACK)          # strap to the apex
    c.rounded_rect(618, 624, 76, 52, 16, BLACK)
    c.rounded_rect(706, 624, 76, 52, 16, BLACK)
    c.rect(690, 640, 20, 10, BLACK)
    c.line(634, 666, 662, 634, 9, (120, 170, 220))  # lens glints
    c.line(722, 666, 750, 634, 9, (120, 170, 220))
    # cheeky grin + cheek + sweat
    c.arc(688, 714, 34, 15, 150, 9, INK)
    c.ellipse(636, 720, 20, 12, PINK_L)
    c.polygon([(800, 566), (784, 600), (816, 600)], SWEAT)
    c.circle(800, 602, 16, SWEAT)
    # arm back to the suitcase
    c.line(606, 746, 540, 806, 18, SPONGE)
    c.arc(606, 746, 11, 0, 360, 5, INK)
    # suitcase
    c.arc(512, 800, 30, 180, 360, 10, SUIT_D)
    c.rounded_rect(438, 798, 150, 98, 16, INK)
    c.rounded_rect(445, 805, 136, 84, 12, SUIT)
    c.rect(445, 838, 136, 10, SUIT_D)
    c.rect(498, 805, 12, 84, SUIT_D)
    c.circle(478, 826, 13, MILK_L)        # travel stickers
    c.circle(548, 862, 11, PINK_L)
    c.circle(512, 812, 13, WHITE)         # hand on handle

    # soft dark vignette at the room corners
    c.ellipse_alpha(0, 0, 190, 190, BLACK, 0.22)
    c.ellipse_alpha(W, 0, 190, 190, BLACK, 0.22)
    c.ellipse_alpha(0, W, 200, 200, BLACK, 0.22)
    c.ellipse_alpha(W, W, 200, 200, BLACK, 0.22)

    return c


def downsample(c):
    """Box-downsample the 2x buffer to W x W RGB bytes."""
    src = c.buf
    out = bytearray(W * W * 3)
    row = AW * 3
    for y in range(W):
        r0 = (2 * y) * row
        r1 = r0 + row
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, downsample(draw()))
    print(f"wrote {path}: {W}x{W} PNG, {size} bytes")


if __name__ == "__main__":
    main()
