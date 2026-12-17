#!/usr/bin/env python3
"""Silenced by the Tail — a caption-free cartoon drawn with the stdlib only.

An impossibly sleepy orange cat sleeps blissfully on a big cushion while its
long striped tail, apparently acting on its own, wraps twice around a small
panicking alarm clock and muzzles its screaming mouth.  The clock strains,
kicks, flails and sweats; the cat does not stir.  Sunrise in the window says
it is long past wake-up time.  No text, letters or numerals anywhere: the
clock face carries plain tick dots only.

Rendering: a tiny deterministic rasteriser (ellipses, polygons, thick
polylines) at 2x supersampling, box-downscaled to 1024x1024, written as a
PNG via zlib+struct.  No PIL, no network, no randomness, no wall clock.
"""
import math
import os
import struct
import sys
import zlib

SS = 2                      # supersampling factor
W = H = 1024
CW = W * SS                 # canvas size

# palette (r, g, b)
INK = (74, 44, 38)          # warm dark-brown outline
WALL_TOP = (168, 216, 238)
WALL_BOT = (255, 227, 178)
SUN = (255, 183, 71)
SUN_CORE = (255, 214, 110)
HILL = (64, 145, 140)
FRAME = (38, 92, 104)
CUSHION = (122, 74, 140)
CUSHION_D = (94, 54, 112)
BLANKET = (32, 150, 150)
BLANKET_D = (24, 118, 122)
DOT = (255, 214, 110)
CAT = (245, 140, 48)
CAT_L = (255, 170, 80)
CAT_D = (199, 94, 28)
CREAM = (255, 236, 205)
PINK = (244, 130, 150)
PINK_D = (220, 92, 118)
CLOCK = (214, 58, 62)
CLOCK_D = (168, 38, 48)
FACE = (255, 244, 214)
TEAL = (28, 128, 140)
SWEAT = (84, 178, 232)
BUBBLE = (214, 240, 252)
WHITE = (255, 255, 255)

canvas = bytearray(CW * CW * 3)


def put_row(y, x0, x1, col):
    if y < 0 or y >= CW:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    canvas[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def gradient(top, bot):
    for y in range(CW):
        t = y / (CW - 1)
        col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        put_row(y, 0, CW - 1, col)


def ellipse(cx, cy, rx, ry, col, rot=0.0):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    if rot == 0.0:
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            put_row(y, int(cx - dx), int(cx + dx), col)
        return
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    ext = math.sqrt(rx * rx + ry * ry)
    for y in range(int(cy - ext), int(cy + ext) + 1):
        if y < 0 or y >= CW:
            continue
        dy = y - cy
        # solve for x range of rotated ellipse on this row (sample ends)
        lo = hi = None
        # quadratic in dx: ((dx*ca+dy*sa)/rx)^2 + ((-dx*sa+dy*ca)/ry)^2 = 1
        A = (ca / rx) ** 2 + (sa / ry) ** 2
        B = 2 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
        C = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1
        disc = B * B - 4 * A * C
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        lo = (-B - sq) / (2 * A)
        hi = (-B + sq) / (2 * A)
        put_row(y, int(cx + lo), int(cx + hi), col)


def polygon(points, col):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            put_row(y, int(nodes[i]), int(nodes[i + 1]), col)


def thick_line(p1, p2, width, col):
    (x1, y1), (x2, y2) = p1, p2
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * width / 2, dx / ln * width / 2
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
    ellipse(x1, y1, width / 2, width / 2, col)
    ellipse(x2, y2, width / 2, width / 2, col)


def polyline(points, width, col):
    for a, b in zip(points, points[1:]):
        thick_line(a, b, width, col)


def curve(points, width, col, steps=40):
    """Catmull-Rom spline through points, stroked thick."""
    pts = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(len(pts) - 3):
        p0, p1, p2, p3 = pts[i:i + 4]
        for s in range(steps // max(1, len(points) - 1) + 1):
            t = s / (steps // max(1, len(points) - 1) + 1)
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t +
                       (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                       (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    out.append(points[-1])
    polyline(out, width, col)


def arc(cx, cy, rx, ry, a0, a1, width, col, rot=0.0):
    pts = []
    n = max(8, int(abs(a1 - a0) / 6))
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    polyline(pts, width, col)


def outlined_ellipse(cx, cy, rx, ry, col, rot=0.0, ow=7):
    ellipse(cx, cy, rx + ow / 2, ry + ow / 2, INK, rot)
    ellipse(cx, cy, rx, ry, col, rot)


def teardrop(cx, cy, r, col, tilt=0):
    a = math.radians(tilt)
    tip = (cx + math.sin(a) * r * 1.9, cy - math.cos(a) * r * 1.9)
    polygon([tip, (cx - r * 0.85, cy + r * 0.4), (cx + r * 0.85, cy + r * 0.4)], col)
    ellipse(cx, cy + r * 0.35, r * 0.9, r * 0.9, col)
    ellipse(cx - r * 0.3, cy + r * 0.1, r * 0.28, r * 0.4, WHITE)


# ---------------------------------------------------------------- scene
def draw():
    gradient(WALL_TOP, WALL_BOT)

    # --- sunrise window, top left: it is morning, loudly ---
    polygon([(78, 66), (372, 66), (372, 348), (78, 348)], FRAME)
    polygon([(96, 84), (354, 84), (354, 330), (96, 330)], (255, 224, 150))
    for i in range(8):  # short sun rays, kept inside the panes
        a = math.radians(i * 45 + 20)
        thick_line((225 + 74 * math.cos(a), 222 + 74 * math.sin(a)),
                   (225 + 98 * math.cos(a), 222 + 98 * math.sin(a)), 12, SUN)
    ellipse(225, 222, 62, 62, SUN)
    ellipse(225, 222, 44, 44, SUN_CORE)
    polygon([(96, 330), (96, 300), (180, 272), (268, 304), (354, 278),
             (354, 330)], HILL)
    thick_line((225, 84), (225, 330), 14, FRAME)
    thick_line((96, 207), (354, 207), 14, FRAME)
    polygon([(60, 348), (390, 348), (404, 376), (46, 376)], FRAME)

    # --- giant cushion + blanket the cat has claimed ---
    outlined_ellipse(492, 806, 452, 196, CUSHION, ow=9)
    ellipse(492, 782, 420, 168, CUSHION_D)
    outlined_ellipse(492, 772, 404, 158, BLANKET, ow=8)
    for (x, y, r) in [(180, 800, 17), (300, 852, 14), (452, 876, 16),
                      (618, 858, 14), (742, 812, 16), (828, 758, 13),
                      (128, 738, 13), (700, 742, 12)]:
        ellipse(x, y, r, r, DOT)
    arc(492, 772, 404, 158, 18, 162, 10, BLANKET_D)

    # --- tail, behind everything: from the body up to the clock ---
    tail_path = [(742, 726), (852, 742), (918, 660), (922, 548), (884, 462)]
    curve(tail_path, 62, INK)
    curve(tail_path, 48, CAT)
    for (x, y, a) in [(838, 736, 78), (902, 678, 40), (920, 596, 8)]:
        thick_line((x - 20 * math.cos(math.radians(a)),
                    y - 20 * math.sin(math.radians(a))),
                   (x + 20 * math.cos(math.radians(a)),
                    y + 20 * math.sin(math.radians(a))), 17, CAT_D)

    # --- cat body: one huge, unbothered loaf ---
    outlined_ellipse(462, 652, 352, 204, CAT, rot=-6, ow=9)
    ellipse(486, 716, 238, 118, CREAM, rot=-6)
    arc(392, 742, 150, 86, 24, 128, 8, CAT_D)   # tucked front leg over belly
    for (x, y, a) in [(612, 526, 24), (692, 566, 38)]:
        arc(x, y, 52, 84, 122, 192, 18, CAT_D, rot=a - 30)
    arc(520, 640, 300, 168, 96, 168, 8, CAT_D)   # curl line: head meets body
    # hind paw draped over the blanket, toe beans up
    outlined_ellipse(648, 812, 104, 52, CAT_L, rot=-14, ow=7)
    for (x, y) in [(600, 796), (642, 784), (684, 788)]:
        ellipse(x, y, 15, 19, PINK, rot=-14)
    ellipse(644, 822, 30, 20, PINK, rot=-14)

    # --- head: bliss, ears, one paw pressed over its own ear ---
    polygon([(176, 442), (196, 296), (300, 384)], INK)
    polygon([(186, 430), (204, 322), (284, 388)], CAT)
    polygon([(208, 402), (218, 348), (262, 388)], PINK)
    polygon([(404, 372), (492, 272), (520, 424)], INK)
    polygon([(414, 376), (484, 298), (506, 414)], CAT)
    polygon([(438, 374), (478, 326), (490, 398)], PINK)
    outlined_ellipse(336, 508, 196, 168, CAT, ow=9)
    for x in (286, 336, 386):  # forehead stripes
        thick_line((x, 356), (x, 402), 17, CAT_D)
    ellipse(336, 586, 112, 76, CREAM)          # muzzle
    ellipse(238, 566, 40, 26, PINK)            # blush
    ellipse(434, 566, 40, 26, PINK)
    arc(262, 512, 44, 30, 18, 162, 13, INK)   # closed, contented eyes
    arc(410, 512, 44, 30, 18, 162, 13, INK)
    polygon([(312, 556), (360, 556), (336, 584)], PINK_D)   # nose
    arc(312, 586, 26, 22, 8, 150, 10, INK)     # smile, two halves
    arc(360, 586, 26, 22, 30, 172, 10, INK)
    for (y, dy) in [(566, -12), (592, 0), (618, 14)]:       # whiskers
        thick_line((200, y), (118, y + dy), 7, INK)
        thick_line((472, y), (540, y + dy), 7, INK)
    # paw clamped over the right ear: hearing nothing, on purpose.
    # Toe bumps on its top edge make it read as a paw, not a patch.
    for (x, y) in [(452, 386), (492, 372), (530, 386)]:
        outlined_ellipse(x, y, 26, 26, CAT_L, ow=6)
    outlined_ellipse(492, 424, 76, 48, CAT_L, rot=30, ow=7)
    ellipse(492, 430, 30, 20, PINK, rot=30)
    for (x, y) in [(452, 408), (492, 398), (530, 410)]:
        ellipse(x, y, 11, 13, PINK)

    # --- sleep bubbles drifting up from the cat, one with a crescent ---
    for (x, y, r) in [(512, 330, 19), (562, 258, 29), (632, 168, 45)]:
        ellipse(x, y, r, r, BUBBLE)
        arc(x, y, r, r, 0, 360, 6, TEAL)
        ellipse(x - r * 0.35, y - r * 0.4, r * 0.22, r * 0.14, WHITE, rot=-30)
    ellipse(624, 168, 25, 25, SUN)
    ellipse(638, 160, 21, 21, BUBBLE)

    # --- the clock: small, red, and losing badly ---
    cx, cy = 818, 446
    # flailing arms first (behind body): one shoves at the tail wrap,
    # the other waves for help nobody is coming to give
    polyline([(716, 512), (664, 520), (676, 566)], 32, INK)
    polyline([(716, 512), (664, 520), (676, 566)], 20, CLOCK_D)
    outlined_ellipse(680, 578, 31, 31, FACE, ow=6)   # shoving the wrap
    polyline([(914, 492), (972, 438), (976, 366)], 32, INK)
    polyline([(914, 492), (972, 438), (976, 366)], 20, CLOCK_D)
    outlined_ellipse(976, 354, 30, 30, FACE, ow=6)
    for a in (-38, 0, 38):  # waving fingers
        thick_line((976, 340), (976 + 32 * math.sin(math.radians(a)),
                                340 - 32 * math.cos(math.radians(a))), 11, INK)
    # kicking legs, feet braced and scrabbling against the cushion
    polyline([(766, 572), (726, 650), (668, 658)], 32, INK)
    polyline([(766, 572), (726, 650), (668, 658)], 20, CLOCK_D)
    outlined_ellipse(654, 660, 40, 23, TEAL, rot=-8, ow=6)
    polyline([(870, 572), (904, 646), (954, 630)], 32, INK)
    polyline([(870, 572), (904, 646), (954, 630)], 20, CLOCK_D)
    outlined_ellipse(966, 626, 40, 23, TEAL, rot=10, ow=6)
    # bells: proper little domes, tilted in panic, hammer between them
    thick_line((cx - 58, cy - 112), (cx - 102, cy - 150), 19, INK)
    thick_line((cx + 58, cy - 112), (cx + 106, cy - 142), 19, INK)
    outlined_ellipse(cx - 112, cy - 158, 54, 36, SUN, rot=-30, ow=8)
    outlined_ellipse(cx + 116, cy - 150, 54, 36, SUN, rot=24, ow=8)
    arc(cx - 112, cy - 158, 54, 36, 18, 162, 8, (214, 140, 32), rot=-30)
    arc(cx + 116, cy - 150, 54, 36, 18, 162, 8, (214, 140, 32), rot=24)
    ellipse(cx - 128, cy - 170, 16, 9, WHITE, rot=-30)
    ellipse(cx + 100, cy - 164, 16, 9, WHITE, rot=24)
    thick_line((cx, cy - 126), (cx - 30, cy - 176), 15, INK)
    ellipse(cx - 34, cy - 182, 20, 20, CLOCK)
    arc(cx - 34, cy - 182, 20, 20, 0, 360, 6, INK)
    # short vibration ticks beside the bells (effort, not clutter)
    for (x, y, a) in [(648, 252, 160), (640, 310, 185), (972, 238, 20),
                      (984, 296, -5)]:
        thick_line((x, y), (x + 34 * math.cos(math.radians(a)),
                            y + 34 * math.sin(math.radians(a))), 10, TEAL)
    # body + face, big enough to read at thumbnail size
    outlined_ellipse(cx, cy, 134, 134, CLOCK, ow=9)
    ellipse(cx, cy, 108, 108, FACE)
    arc(cx, cy, 108, 108, 0, 360, 7, CLOCK_D)
    for i in range(12):  # tick dots only — no numerals, ever
        a = math.radians(i * 30)
        r = 9 if i % 3 == 0 else 6
        ellipse(cx + 90 * math.sin(a), cy - 90 * math.cos(a), r, r, INK)
    # bulging eyes, pupils straining toward the cat
    for ex in (cx - 44, cx + 44):
        ellipse(ex, cy - 42, 30, 35, WHITE)
        arc(ex, cy - 42, 30, 35, 0, 360, 6, INK)
        ellipse(ex - 12, cy - 33, 11, 14, INK)
        ellipse(ex - 15, cy - 40, 4, 5, WHITE)
    arc(cx - 44, cy - 84, 33, 17, 195, 340, 11, INK)   # raised brows
    arc(cx + 44, cy - 84, 33, 17, 200, 345, 11, INK)
    # hands: seven o'clock, long past due
    thick_line((cx, cy + 8), (cx, cy - 68), 13, INK)
    thick_line((cx, cy + 8), (cx - 48, cy + 44), 15, INK)
    ellipse(cx, cy + 8, 13, 13, CLOCK)
    # puffed cheeks: the scream is in there, it just cannot get out
    outlined_ellipse(cx - 72, cy + 52, 34, 30, (255, 214, 170), ow=6)
    outlined_ellipse(cx + 72, cy + 52, 34, 30, (255, 214, 170), ow=6)
    outlined_ellipse(cx, cy + 66, 36, 28, (140, 34, 44), ow=6)
    ellipse(cx, cy + 79, 21, 12, PINK_D)

    # --- the muzzle: tail wraps twice around the clock's mouth ---
    wrap1 = [(692, 500), (782, 536), (878, 528), (946, 478)]
    curve(wrap1, 60, INK)
    curve(wrap1, 47, CAT)
    wrap2 = [(704, 560), (798, 592), (892, 576), (942, 526)]
    curve(wrap2, 56, INK)
    curve(wrap2, 44, CAT_L)
    for (x, y) in [(766, 528), (856, 532), (788, 586), (872, 574)]:
        thick_line((x, y - 19), (x + 6, y + 19), 15, CAT_D)
    # fluffy tail tip flopped over the wrap, utterly relaxed
    outlined_ellipse(686, 486, 46, 35, CAT_L, rot=-24, ow=7)
    thick_line((662, 470), (686, 504), 13, CAT_D)
    thick_line((688, 462), (710, 496), 13, CAT_D)
    # --- sweat flying off the clock ---
    teardrop(626, 386, 18, SWEAT, tilt=-28)
    teardrop(966, 176, 21, SWEAT, tilt=18)
    teardrop(700, 210, 16, SWEAT, tilt=-18)


def downscale():
    rows = []
    for y in range(H):
        row = bytearray()
        base = (y * SS) * CW * 3
        for x in range(W):
            i = base + x * SS * 3
            j = i + CW * 3
            row += bytes((
                (canvas[i] + canvas[i + 3] + canvas[j] + canvas[j + 3]) >> 2,
                (canvas[i + 1] + canvas[i + 4] + canvas[j + 1] + canvas[j + 4]) >> 2,
                (canvas[i + 2] + canvas[i + 5] + canvas[j + 2] + canvas[j + 5]) >> 2,
            ))
        rows.append(b"\x00" + bytes(row))
    return b"".join(rows)


def write_png(path, raw):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out = os.environ.get("ENTRY_OUT") or (sys.argv[1] if len(sys.argv) > 1
                                         else "/output/entry.png")
    draw()
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    size = write_png(out, downscale())
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
