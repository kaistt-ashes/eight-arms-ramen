#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot.

A deterministic, standard-library-only procedural illustration.
Draws a very focused octopus chef running a busy ramen kitchen:
each of its eight arms is doing a different job at the same time.
Writes one square 1024x1024 PNG.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image size
SS = 2               # supersampling factor (drawn at 2048, averaged down)
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
INK      = (74, 32, 38)      # warm dark outline
WALL_TOP = (248, 196, 116)
WALL_BOT = (232, 132, 74)
TILE     = (250, 222, 170)
TILE_LN  = (214, 148, 92)
WOOD     = (146, 82, 44)
WOOD_DK  = (110, 58, 32)
WOOD_LT  = (186, 116, 62)
CREAM    = (255, 243, 214)
PAPER    = (255, 250, 235)
RED      = (205, 52, 44)
RED_DK   = (158, 34, 34)
ORANGE   = (244, 128, 46)
GOLD     = (250, 190, 64)
TEAL     = (28, 128, 128)
TEAL_DK  = (18, 92, 98)
OCTO     = (238, 96, 84)     # coral octopus
OCTO_DK  = (196, 62, 62)
OCTO_LT  = (252, 152, 128)
SUCKER   = (255, 214, 190)
BROTH    = (250, 178, 84)
NOODLE   = (252, 220, 140)
NOODLE_DK = (232, 178, 84)
GREEN    = (74, 168, 74)
GREEN_DK = (44, 122, 58)
EGG      = (255, 248, 230)
YOLK     = (250, 166, 40)
STEEL    = (196, 204, 210)
STEEL_DK = (128, 140, 150)
BLACK    = (40, 26, 30)
WHITE    = (255, 255, 255)
PINK     = (252, 160, 150)
CAT      = (250, 176, 92)
CAT_DK   = (214, 128, 60)
BUNNY    = (240, 232, 238)
BUNNY_PK = (250, 178, 196)


class Canvas:
    """Tiny span-fill rasteriser. All coordinates are in 1024-space."""

    def __init__(self):
        self.buf = bytearray(W * H * 3)

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    @staticmethod
    def _s(v):
        return int(round(v * SS))

    # -- shapes --------------------------------------------------------
    def rect(self, x, y, w, h, color):
        x0, x1 = self._s(x), self._s(x + w) - 1
        for yy in range(self._s(y), self._s(y + h)):
            self._span(yy, x0, x1, color)

    def vgradient(self, x, y, w, h, top, bot):
        x0, x1 = self._s(x), self._s(x + w) - 1
        y0, y1 = self._s(y), self._s(y + h)
        for yy in range(y0, y1):
            t = (yy - y0) / max(1, (y1 - y0 - 1))
            c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self._span(yy, x0, x1, c)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = self._s(cx), self._s(cy), self._s(rx), self._s(ry)
        if rx <= 0 or ry <= 0:
            return
        for yy in range(cy - ry, cy + ry + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = int(rx * math.sqrt(1 - t * t))
            self._span(yy, cx - dx, cx + dx, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color):
        p = [(self._s(x), self._s(y)) for x, y in pts]
        ys = [q[1] for q in p]
        for yy in range(min(ys), max(ys) + 1):
            nodes = []
            for i in range(len(p)):
                x1, y1 = p[i]
                x2, y2 = p[(i + 1) % len(p)]
                if y1 == y2:
                    continue
                if min(y1, y2) <= yy < max(y1, y2):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(math.ceil(nodes[i])),
                           int(math.floor(nodes[i + 1])), color)

    def rrect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def line(self, x1, y1, x2, y2, width, color):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(1.0, width * 0.32)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2, color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color)

    @staticmethod
    def bezier(p0, p1, p2, p3, n=42):
        pts = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            x = (u**3 * p0[0] + 3 * u * u * t * p1[0]
                 + 3 * u * t * t * p2[0] + t**3 * p3[0])
            y = (u**3 * p0[1] + 3 * u * u * t * p1[1]
                 + 3 * u * t * t * p2[1] + t**3 * p3[1])
            pts.append((x, y))
        return pts

    def curve(self, p0, p1, p2, p3, width, color):
        self.polyline(self.bezier(p0, p1, p2, p3), width, color)

    def outlined_curve(self, p0, p1, p2, p3, width, fill, outline=INK):
        self.curve(p0, p1, p2, p3, width + 11, outline)
        self.curve(p0, p1, p2, p3, width, fill)

    def outlined_ellipse(self, cx, cy, rx, ry, fill, outline=INK, ow=5):
        self.ellipse(cx, cy, rx + ow, ry + ow, outline)
        self.ellipse(cx, cy, rx, ry, fill)

    # -- output --------------------------------------------------------
    def downsample(self):
        """Average each SSxSS block -> SIZE x SIZE RGB bytes."""
        out = bytearray(SIZE * SIZE * 3)
        src = self.buf
        for y in range(SIZE):
            r0 = (2 * y) * W * 3
            r1 = (2 * y + 1) * W * 3
            o = y * SIZE * 3
            for x in range(SIZE):
                i0 = r0 + 6 * x
                i1 = r1 + 6 * x
                j = o + 3 * x
                out[j]     = (src[i0]     + src[i0 + 3] +
                              src[i1]     + src[i1 + 3]) >> 2
                out[j + 1] = (src[i0 + 1] + src[i0 + 4] +
                              src[i1 + 1] + src[i1 + 4]) >> 2
                out[j + 2] = (src[i0 + 2] + src[i0 + 5] +
                              src[i1 + 2] + src[i1 + 5]) >> 2
        return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ------------------------------------------------------------------ props
def steam(c, x, y, scale=1.0, color=CREAM):
    """Two wavy steam curls rising from (x, y)."""
    for dx, ph in ((-26, 0.0), (24, 2.1)):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((x + dx * scale + 16 * scale * math.sin(ph + t * 5.2),
                        y - t * 105 * scale))
        c.polyline(pts, 13 * scale, color)


def bowl(c, cx, cy, r, body=TEAL, rim=CREAM):
    """Ramen bowl centred at (cx, cy) with radius r; returns broth y."""
    # foot
    c.polygon([(cx - r * 0.42, cy + r * 0.78), (cx + r * 0.42, cy + r * 0.78),
               (cx + r * 0.34, cy + r * 1.02), (cx - r * 0.34, cy + r * 1.02)],
              INK)
    # body: lower half-disc approximated with stacked ellipses
    c.ellipse(cx, cy, r + 5, r * 0.86 + 5, INK)
    c.ellipse(cx, cy, r, r * 0.86, body)
    # cover the top of the body ellipse with the broth surface
    c.outlined_ellipse(cx, cy - r * 0.30, r, r * 0.34, BROTH, INK, 5)
    # noodle swirls on the broth
    for dx, dy, rr in ((-0.38, -0.34, 0.30), (0.05, -0.26, 0.34),
                       (0.42, -0.36, 0.26)):
        c.ellipse(cx + dx * r, cy + dy * r, rr * r, rr * r * 0.42, NOODLE)
        c.ellipse(cx + dx * r, cy + dy * r, rr * r * 0.55,
                   rr * r * 0.22, NOODLE_DK)
    # egg half + greens + narutomaki swirl
    c.ellipse(cx - r * 0.55, cy - r * 0.42, r * 0.20, r * 0.15, EGG)
    c.circle(cx - r * 0.55, cy - r * 0.44, r * 0.085, YOLK)
    c.circle(cx + r * 0.58, cy - r * 0.40, r * 0.16, WHITE)
    c.circle(cx + r * 0.58, cy - r * 0.40, r * 0.10, PINK)
    c.circle(cx + r * 0.58, cy - r * 0.40, r * 0.045, WHITE)
    for dx, dy in ((-0.1, -0.48), (0.18, -0.44), (-0.28, -0.24),
                   (0.3, -0.2), (0.0, -0.34)):
        c.circle(cx + dx * r, cy + dy * r, max(3, r * 0.05), GREEN)
    # rim stripe + body decoration
    c.ellipse(cx, cy + r * 0.34, r * 0.62, r * 0.16, rim)
    c.ellipse(cx, cy + r * 0.34, r * 0.62, r * 0.16, body)
    c.circle(cx, cy + r * 0.36, r * 0.13, rim)
    c.circle(cx, cy + r * 0.36, r * 0.07, RED)
    return cy - r * 0.30


def lantern(c, cx, cy, r, color=RED):
    c.line(cx, 0, cx, cy - r, 5, INK)
    c.circle(cx, cy, r + 26, (252, 214, 140))       # warm glow
    c.circle(cx, cy, r + 12, (252, 196, 110))
    c.outlined_ellipse(cx, cy, r, r * 1.12, color, INK, 4)
    for t in (-0.55, 0.0, 0.55):                    # ribs
        c.ellipse(cx, cy + t * r, r * math.sqrt(max(0.05, 1 - t * t)),
                  r * 0.16, RED_DK if color == RED else ORANGE)
        c.ellipse(cx, cy + t * r, r * math.sqrt(max(0.05, 1 - t * t)),
                  r * 0.10, color)
    c.rect(cx - r * 0.34, cy - r * 1.22, r * 0.68, r * 0.2, GOLD)
    c.rect(cx - r * 0.34, cy + r * 1.04, r * 0.68, r * 0.2, GOLD)
    # little bowl glyph
    c.ellipse(cx, cy, r * 0.42, r * 0.30, CREAM)
    c.rect(cx - r * 0.46, cy - r * 0.34, r * 0.92, r * 0.30, color)
    c.line(cx - r * 0.3, cy - r * 0.42, cx + r * 0.34, cy - r * 0.62, 5, CREAM)


def jar(c, x, y, w, h, color):
    c.rrect(x, y, w, h, 8, INK)
    c.rrect(x + 4, y + 4, w - 8, h - 8, 6, color)
    c.rect(x + 2, y - 8, w - 4, 12, WOOD_DK)
    c.ellipse(x + w / 2, y + h * 0.55, w * 0.26, h * 0.2, CREAM)


# ------------------------------------------------------------------ scene
def draw(c):
    # ---- kitchen wall -------------------------------------------------
    c.vgradient(0, 0, SIZE, 760, WALL_TOP, WALL_BOT)
    # tile band behind the counter
    c.rect(0, 560, SIZE, 200, TILE)
    for x in range(0, SIZE + 1, 86):
        c.rect(x - 2, 560, 4, 200, TILE_LN)
    for y in (612, 664, 716):
        c.rect(0, y - 2, SIZE, 4, TILE_LN)
    c.rect(0, 556, SIZE, 8, WOOD_DK)

    # noren curtain strip across the top
    c.rect(0, 0, SIZE, 58, TEAL_DK)
    for i in range(6):
        x = i * 172
        c.rect(x, 0, 164, 96, TEAL)
        c.circle(x + 82, 48, 26, CREAM)
        c.circle(x + 82, 48, 17, TEAL)
        c.ellipse(x + 82, 52, 15, 9, CREAM)
    c.rect(0, 92, SIZE, 7, INK)

    lantern(c, 96, 182, 38, RED)
    lantern(c, 928, 182, 38, RED)

    # menu boards (simple glyph rows, no long text)
    for bx, flip in ((34, 1), (906, -1)):
        c.rrect(bx, 300, 84, 190, 10, INK)
        c.rrect(bx + 6, 306, 72, 178, 8, WOOD_DK)
        for i in range(4):
            yy = 336 + i * 40
            c.circle(bx + 26, yy, 11, GOLD)
            c.rect(bx + 46, yy - 4, 26, 8, CREAM)
            c.rect(bx + 46, yy + 8, 18, 6, TILE_LN)

    # ingredient jars on the back ledge, peeking between the bowls
    jar(c, 262, 700, 30, 58, TEAL)
    jar(c, 726, 700, 30, 58, RED)

    # hanging utensils on the left wall
    c.line(70, 540, 70, 596, 6, STEEL_DK)
    c.circle(70, 612, 17, STEEL)
    c.circle(70, 612, 11, STEEL_DK)
    c.line(112, 540, 112, 592, 6, STEEL_DK)
    c.ellipse(112, 610, 13, 20, STEEL)

    # ---- octopus body (mantle) ---------------------------------------
    # lower body behind the counter
    c.polygon([(372, 520), (652, 520), (700, 800), (324, 800)], INK)
    c.polygon([(380, 520), (644, 520), (690, 800), (334, 800)], OCTO)
    # head dome
    c.outlined_ellipse(512, 372, 196, 182, OCTO, INK, 6)
    # mantle spots + sheen
    for (x, y, r) in ((392, 300, 17), (440, 252, 12), (610, 268, 14),
                      (648, 336, 11), (368, 392, 10)):
        c.circle(x, y, r, OCTO_LT)
    c.ellipse(442, 272, 58, 34, OCTO_LT)
    # belly patch
    c.ellipse(512, 560, 118, 96, SUCKER)
    c.ellipse(512, 548, 118, 96, (255, 226, 200))

    # ---- the eight arms ----------------------------------------------
    # (start, ctrl1, ctrl2, end) — four per side, each with its own job
    arms = [
        # left, top to bottom
        ((392, 300), (268, 206), (214, 192), (196, 214)),   # 1 strainer
        ((348, 432), (238, 408), (176, 430), (158, 466)),   # 2 chopsticks
        ((366, 548), (300, 566), (306, 600), (330, 612)),   # 3 sprinkle
        ((424, 650), (386, 628), (402, 574), (448, 578)),   # 4 stir pot
        # right, bottom to top
        ((600, 646), (644, 602), (664, 588), (688, 590)),   # 5 kettle
        ((658, 548), (752, 578), (806, 618), (838, 640)),   # 6 serve tray
        ((676, 432), (788, 412), (836, 410), (856, 400)),   # 7 order ticket
        ((632, 300), (718, 216), (756, 192), (786, 190)),   # 8 service bell
    ]
    arm_pts = []
    for (p0, p1, p2, p3) in arms:
        c.outlined_curve(p0, p1, p2, p3, 46, OCTO)
        arm_pts.append(c.bezier(p0, p1, p2, p3))
    # suckers along the underside of every arm
    for pts in arm_pts:
        for i in range(6, len(pts) - 2, 6):
            x, y = pts[i]
            c.circle(x, y + 12, 7.5, SUCKER)
            c.circle(x, y + 12, 3.5, OCTO_DK)
    # curled tips
    for (_, _, _, (ex, ey)) in arms:
        c.circle(ex, ey, 24, OCTO)
        c.circle(ex, ey, 24, OCTO)

    # ---- face: total concentration ------------------------------------
    # chef headband (hachimaki) with red disc and fluttering tails
    c.polygon([(330, 268), (694, 268), (700, 330), (324, 330)], INK)
    c.polygon([(336, 274), (688, 274), (693, 324), (331, 324)], WHITE)
    c.circle(512, 299, 25, RED)
    c.circle(512, 299, 11, CREAM)
    # knot + short fluttering tails on the right
    c.circle(698, 300, 16, WHITE)
    c.polygon([(704, 290), (758, 262), (768, 284), (710, 316)], INK)
    c.polygon([(706, 294), (752, 269), (760, 285), (711, 311)], WHITE)
    c.polygon([(706, 312), (752, 338), (740, 360), (704, 332)], INK)
    c.polygon([(708, 315), (746, 338), (737, 353), (708, 328)], WHITE)
    # sweat drop of effort, flying off the left side
    c.polygon([(306, 142), (326, 180), (286, 180)], (120, 200, 240))
    c.circle(306, 177, 16, (120, 200, 240))
    c.circle(300, 171, 6, WHITE)

    # determined brows
    c.line(404, 384, 478, 404, 15, INK)
    c.line(620, 384, 546, 404, 15, INK)
    # eyes locked onto the pot
    for ex in (446, 578):
        c.outlined_ellipse(ex, 438, 40, 46, WHITE, INK, 5)
        c.circle(ex + (6 if ex < 512 else -6), 452, 19, BLACK)
        c.circle(ex + (12 if ex < 512 else 0), 444, 7, WHITE)
    # blush + open "almost there" mouth
    c.ellipse(392, 500, 30, 16, PINK)
    c.ellipse(632, 500, 30, 16, PINK)
    c.outlined_ellipse(512, 508, 27, 31, (140, 44, 44), INK, 5)
    c.ellipse(512, 524, 17, 12, (240, 120, 120))
    # noodle strand stuck to the cheek (hazard of the job)
    c.curve((640, 470), (668, 500), (650, 528), (664, 552), 8, NOODLE)
    c.curve((640, 470), (668, 500), (650, 528), (664, 552), 3, NOODLE_DK)

    # ---- counter -------------------------------------------------------
    c.rect(0, 764, SIZE, 260, WOOD)
    for x in range(64, SIZE, 128):
        c.rect(x, 792, 6, 232, WOOD_DK)
    c.rect(0, 764, SIZE, 30, WOOD_LT)
    c.rect(0, 790, SIZE, 8, WOOD_DK)
    c.rect(0, 764, SIZE, 6, INK)
    # hanging sign with a bowl glyph, centre front
    c.rrect(452, 852, 120, 92, 12, INK)
    c.rrect(459, 859, 106, 78, 9, TEAL_DK)
    c.ellipse(512, 902, 34, 20, CREAM)
    c.rect(476, 878, 72, 16, TEAL_DK)
    c.line(492, 874, 528, 862, 6, CREAM)
    c.line(500, 878, 536, 868, 6, CREAM)

    # ---- job 4: big broth pot being stirred (centre) ------------------
    pot_x, pot_y = 512, 712
    c.ellipse(pot_x, pot_y + 92, 142, 24, INK)          # burner shadow
    c.polygon([(pot_x - 134, pot_y - 6), (pot_x + 134, pot_y - 6),
               (pot_x + 112, pot_y + 94), (pot_x - 112, pot_y + 94)], INK)
    c.polygon([(pot_x - 126, pot_y), (pot_x + 126, pot_y),
               (pot_x + 105, pot_y + 88), (pot_x - 105, pot_y + 88)], STEEL_DK)
    c.polygon([(pot_x - 126, pot_y), (pot_x - 34, pot_y),
               (pot_x - 48, pot_y + 88), (pot_x - 105, pot_y + 88)], STEEL)
    c.rect(pot_x - 118, pot_y + 34, 236, 10, STEEL)     # pot band
    c.outlined_ellipse(pot_x, pot_y - 4, 134, 32, BROTH, INK, 6)
    for dx, dy, rr in ((-70, -8, 34), (6, 2, 40), (76, -10, 30)):
        c.ellipse(pot_x + dx, pot_y + dy, rr, rr * 0.36, NOODLE)
    for dx, dy in ((-96, 2), (-30, -14), (44, -16), (102, 4), (16, 10)):
        c.circle(pot_x + dx, pot_y + dy, 7, GREEN)
    c.circle(pot_x - 134, pot_y + 26, 15, STEEL_DK)     # handles
    c.circle(pot_x + 134, pot_y + 26, 15, STEEL_DK)
    # flames licking the pot base, on the counter top
    for fx in (-84, -28, 28, 84):
        c.polygon([(pot_x + fx - 16, pot_y + 104), (pot_x + fx, pot_y + 70),
                   (pot_x + fx + 16, pot_y + 104)], ORANGE)
        c.polygon([(pot_x + fx - 8, pot_y + 104), (pot_x + fx, pot_y + 84),
                   (pot_x + fx + 8, pot_y + 104)], GOLD)
    steam(c, pot_x + 66, pot_y - 40, 0.85)
    # ladle from arm 4, swirling in the pot
    c.line(448, 578, 506, 694, 13, WOOD_DK)
    c.line(448, 578, 506, 694, 7, WOOD_LT)
    c.ellipse(514, 700, 30, 15, STEEL)
    c.ellipse(514, 696, 24, 11, BROTH)
    # motion arcs for the stir
    for r in (58, 84):
        pts = [(pot_x + r * math.cos(a), pot_y - 30 + r * 0.34 * math.sin(a))
               for a in [math.radians(d) for d in range(195, 316, 8)]]
        c.polyline(pts, 7, CREAM)

    # ---- job 2: chopsticks pulling noodles sky-high (left bowl) -------
    bowl(c, 168, 742, 86, RED)
    # noodle curtain from chopstick tips down into the bowl
    for i, dx in enumerate(range(-44, 48, 11)):
        sway = 10 * math.sin(i * 1.7)
        pts = [(150 + dx * 0.55, 392),
               (158 + dx * 0.8 + sway, 520),
               (166 + dx + sway * 0.5, 640),
               (168 + dx, 716)]
        c.polyline(pts, 7, NOODLE)
        c.polyline([(x + 3, y) for x, y in pts], 2.5, NOODLE_DK)
    c.ellipse(150, 392, 52, 20, NOODLE)                 # noodle bundle
    c.ellipse(150, 386, 40, 14, NOODLE_DK)
    # chopsticks gripped by arm 2
    c.line(158, 466, 196, 372, 11, WOOD_DK)
    c.line(140, 458, 108, 366, 11, WOOD_DK)
    steam(c, 238, 700, 0.8)

    # ---- job 3: sprinkling spring onions (small bowl, left-centre) ----
    bowl(c, 336, 758, 62, TEAL)
    for i in range(16):                                  # falling greens
        fx = 312 + (i * 37) % 52
        fy = 640 + (i * 53) % 84
        c.circle(fx, fy, 6, GREEN if i % 2 else GREEN_DK)
        c.circle(fx, fy, 2.5, CREAM)
    c.circle(330, 612, 13, GREEN)                        # pinch of greens
    c.circle(344, 606, 10, GREEN_DK)
    steam(c, 336, 716, 0.65)

    # ---- job 5: kettle pouring broth (right bowl) ---------------------
    bowl(c, 772, 758, 66, RED)
    # broth stream
    c.line(742, 640, 764, 724, 12, BROTH)
    c.line(742, 640, 764, 724, 5, GOLD)
    for i in range(5):
        c.circle(748 + i * 5, 656 + i * 16, 5, BROTH)
    # tilted kettle held by arm 5
    c.outlined_ellipse(700, 606, 56, 48, STEEL, INK, 5)
    c.ellipse(684, 590, 26, 20, WHITE)
    c.polygon([(742, 574), (786, 622), (752, 646), (716, 606)], INK)
    c.polygon([(740, 582), (776, 620), (750, 638), (722, 604)], STEEL)
    c.circle(700, 556, 13, WOOD_DK)                      # lid knob
    pts = [(664, 578), (640, 540), (668, 512), (706, 528)]
    c.polyline(pts, 12, INK)
    c.polyline(pts, 6, STEEL_DK)
    steam(c, 806, 714, 0.65)

    # ---- job 6: serving a bowl on a tray (right) ----------------------
    c.ellipse(878, 648, 104, 20, INK)
    c.ellipse(878, 643, 100, 18, WOOD_DK)
    c.ellipse(878, 640, 92, 15, WOOD_LT)
    bowl(c, 878, 612, 64, TEAL)
    steam(c, 878, 566, 0.7)
    # speed lines: service is FAST here
    for dy in (-26, 0, 26):
        c.line(748, 636 + dy, 806, 636 + dy, 7, CREAM)

    # ---- job 1: noodle strainer lifted high (top-left) ----------------
    # drips falling from the strainer
    for i, dx in enumerate((-38, -12, 16, 40)):
        for j in range(3):
            c.circle(196 + dx, 306 + j * 34 + (i % 2) * 12, 6,
                     (140, 206, 240))
    # basket
    c.polygon([(122, 242), (270, 242), (232, 318), (160, 318)], INK)
    c.polygon([(130, 248), (262, 248), (230, 310), (162, 310)], STEEL_DK)
    for i in range(5):                                   # mesh lines
        x = 150 + i * 24
        c.line(x, 254, x - 6 + i * 3, 304, 4, STEEL)
    c.line(138, 280, 254, 280, 4, STEEL)
    c.outlined_ellipse(196, 242, 74, 22, NOODLE, INK, 5)
    c.ellipse(196, 236, 50, 14, NOODLE_DK)
    c.ellipse(176, 230, 28, 10, NOODLE)
    c.line(196, 234, 196, 200, 12, WOOD_DK)              # handle to the arm

    # ---- job 8: ringing the service bell (top-right) ------------------
    for r in (58, 84):                                   # ring waves
        pts = [(820 + r * math.cos(a), 204 + r * math.sin(a))
               for a in [math.radians(d) for d in range(-62, 42, 8)]]
        c.polyline(pts, 7, GOLD)
    c.ellipse(820, 264, 62, 15, INK)                     # bell base
    c.ellipse(820, 260, 58, 13, WOOD_DK)
    c.polygon([(766, 260), (778, 204), (820, 182), (862, 204), (874, 260)],
              INK)
    c.polygon([(775, 258), (786, 208), (820, 190), (854, 208), (865, 258)],
              GOLD)
    c.ellipse(798, 218, 15, 24, (255, 232, 160))
    c.circle(820, 176, 14, RED)                          # button the arm taps
    c.circle(815, 171, 5, PINK)

    # ---- job 7: waving the order ticket (right) -----------------------
    for dx, dy in ((-96, -52), (-104, -6), (-92, 40)):   # wave motion
        pts = [(878 + dx + 26 * math.cos(a), 386 + dy + 26 * math.sin(a))
               for a in [math.radians(d) for d in range(120, 251, 10)]]
        c.polyline(pts, 6, CREAM)
    c.polygon([(856, 300), (946, 322), (928, 428), (842, 404)], INK)
    c.polygon([(862, 308), (938, 328), (922, 420), (850, 398)], PAPER)
    c.circle(898, 338, 13, RED)                          # stamp
    c.circle(898, 338, 7, PAPER)
    for i in range(3):
        yy = 364 + i * 20
        c.line(868, yy, 918 - i * 12, yy + 6, 6, TILE_LN)
    # extra tickets pinned on a rail behind
    c.line(700, 470, 990, 470, 6, STEEL_DK)
    for tx in (724, 790, 940):
        c.polygon([(tx, 470), (tx + 44, 470), (tx + 40, 528), (tx + 4, 528)],
                  INK)
        c.polygon([(tx + 4, 474), (tx + 40, 474), (tx + 37, 524),
                   (tx + 7, 524)], PAPER)
        c.line(tx + 11, 492, tx + 33, 492, 5, TILE_LN)
        c.line(tx + 11, 506, tx + 28, 506, 5, TILE_LN)

    # ---- grips: a coral fingertip on every prop, so all 8 jobs read --
    for gx, gy in ((196, 212),    # strainer handle
                   (158, 466),    # chopsticks
                   (448, 578),    # ladle
                   (688, 590),    # kettle
                   (838, 646),    # serving tray edge
                   (854, 402),    # order ticket corner
                   (788, 192)):   # bell dome, mid-ring
        c.outlined_ellipse(gx, gy, 21, 21, OCTO, INK, 5)
        c.circle(gx - 5, gy + 6, 6, SUCKER)
    # sprinkle grip sits behind its pinch of greens
    c.outlined_ellipse(330, 612, 21, 21, OCTO, INK, 5)
    c.circle(330, 606, 13, GREEN)
    c.circle(344, 600, 10, GREEN_DK)
    c.circle(322, 600, 8, GREEN_DK)

    # ---- customers: a cat and a bunny, very impressed -----------------
    # cat, bottom-left
    c.polygon([(52, 884), (66, 820), (112, 862)], INK)
    c.polygon([(58, 876), (70, 834), (104, 862)], CAT)
    c.polygon([(150, 884), (138, 820), (92, 862)], INK)
    c.polygon([(144, 876), (134, 834), (100, 862)], CAT)
    c.polygon([(70, 862), (76, 842), (94, 858)], PINK)
    c.polygon([(132, 862), (126, 842), (108, 858)], PINK)
    c.outlined_ellipse(101, 916, 66, 58, CAT, INK, 5)
    for ex in (78, 124):
        c.circle(ex, 906, 10, BLACK)
        c.circle(ex + 3, 902, 4, WHITE)
    c.polygon([(94, 928), (108, 928), (101, 938)], PINK)
    c.curve((101, 938), (92, 950), (82, 948), (78, 940), 5, INK)
    c.curve((101, 938), (110, 950), (120, 948), (124, 940), 5, INK)
    for s in (-1, 1):
        for dy in (-6, 6):
            c.line(101 + s * 34, 930 + dy, 101 + s * 66, 924 + dy * 2, 4, INK)
    c.circle(196, 884, 15, RED)                          # thought: hearts
    c.circle(216, 884, 15, RED)
    c.polygon([(183, 892), (229, 892), (206, 924)], RED)

    # bunny, bottom-right
    for s in (-1, 1):
        c.outlined_ellipse(923 + s * 30, 838, 19, 62, BUNNY, INK, 5)
        c.ellipse(923 + s * 30, 846, 10, 46, BUNNY_PK)
    c.outlined_ellipse(923, 928, 64, 56, BUNNY, INK, 5)
    for ex in (900, 946):
        c.circle(ex, 918, 10, BLACK)
        c.circle(ex + 3, 914, 4, WHITE)
    c.ellipse(923, 938, 9, 7, PINK)
    c.rrect(912, 950, 22, 20, 4, WHITE)
    c.line(923, 950, 923, 970, 3, TILE_LN)
    c.ellipse(880, 946, 17, 11, PINK)
    c.ellipse(966, 946, 17, 11, PINK)

    # sparkle accents of a job well done
    for (x, y, r) in ((300, 150, 15), (724, 140, 13), (96, 640, 12),
                      (952, 560, 12), (512, 128, 0)):
        if r == 0:
            continue
        c.polygon([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
                   (x + r * 0.28, y + r * 0.28), (x, y + r),
                   (x - r * 0.28, y + r * 0.28), (x - r, y),
                   (x - r * 0.28, y - r * 0.28)], GOLD)

    # warm vignette frame
    for i, col in enumerate((INK, WOOD_DK)):
        t = 10 - i * 5
        c.rect(0, 0, SIZE, t, col)
        c.rect(0, SIZE - t, SIZE, t, col)
        c.rect(0, 0, t, SIZE, col)
        c.rect(SIZE - t, 0, t, SIZE, col)


def main():
    canvas = Canvas()
    draw(canvas)
    rgb = canvas.downsample()
    out_dir = "/output" if os.path.isdir("/output") else "output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, rgb)
    print(f"wrote {path} ({SIZE}x{SIZE}, {size} bytes)")


if __name__ == "__main__":
    main()
