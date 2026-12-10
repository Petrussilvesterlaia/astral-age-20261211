#!/usr/bin/env python3
"""ASTRAL AGE - a 48 second vertical pilot for an 80s New Age space-magic
fantasy series. Every image is drawn procedurally with Pillow and every
sound is synthesised with the standard library; no borrowed assets.

Eight shots of six seconds each. Each shot is a still painting given a
slow zoom/pan, so the still sampled at the middle of each eighth of the
runtime is a representative frame of that shot. A hooded traveller with
a glowing amber lantern-staff recurs through the journey and returns to
the opening ridge at dawn in the final shot.
"""

import math
import os
import random
import struct
import subprocess
import tempfile
import wave

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1296, 2304          # painting size (1.2x the 1080x1920 output)
OUT_W, OUT_H = 1080, 1920
FPS = 24
SHOT_SECONDS = 6
SHOTS = 8
DURATION = SHOT_SECONDS * SHOTS   # 48 seconds

# Palette: deep indigo/violet nebula, magenta, cyan chrome, amber lantern.
INDIGO = (16, 8, 48)
VIOLET = (52, 16, 96)
MAGENTA = (214, 40, 160)
PINK = (255, 110, 200)
CYAN = (80, 230, 255)
ICE = (215, 250, 255)
AMBER = (255, 176, 48)
GOLD = (255, 214, 120)
SILHOUETTE = (7, 4, 24)
CHROME_STOPS = [(0.0, (240, 253, 255)), (0.28, (110, 220, 255)),
                (0.48, (38, 60, 170)), (0.52, (16, 20, 80)),
                (0.62, (255, 120, 215)), (0.82, (90, 40, 160)),
                (1.0, (30, 16, 80))]


# ---------------------------------------------------------------- helpers
def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(w, h, stops):
    """Vertical gradient image from (position, colour) stops."""
    col = Image.new("RGB", (1, h))
    px = []
    for y in range(h):
        t = y / max(1, h - 1)
        for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
            if p0 <= t <= p1:
                px.append(mix(c0, c1, (t - p0) / max(1e-6, p1 - p0)))
                break
        else:
            px.append(stops[-1][1])
    col.putdata(px)
    return col.resize((w, h))


def screen(base, overlay, strength=1.0):
    if strength != 1.0:
        overlay = overlay.point(lambda p: int(p * strength))
    return ImageChops.screen(base, overlay)


def glow_layer(base, draw_fn, blur, strength=1.0):
    """Draw shapes on black, blur them, screen-blend as light."""
    layer = Image.new("RGB", base.size, (0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    return screen(base, layer.filter(ImageFilter.GaussianBlur(blur)), strength)


def stars(img, seed, count=420, ymax=1.0):
    rng = random.Random(seed)
    d = ImageDraw.Draw(img)
    for _ in range(count):
        x, y = rng.uniform(0, W), rng.uniform(0, H * ymax)
        r = rng.choice([1.2, 1.6, 2.2, 3.0, 4.2])
        c = rng.choice([ICE, (255, 255, 255), (170, 220, 255), GOLD])
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
        if r > 3.6:  # a few four-point sparkles
            d.line([x - 16, y, x + 16, y], fill=c, width=2)
            d.line([x, y - 16, x, y + 16], fill=c, width=2)
    return img


def nebula(seed, stops, blobs):
    """Gradient sky with soft coloured nebula clouds and stars."""
    img = vgrad(W, H, stops)
    rng = random.Random(seed)
    layer = Image.new("RGB", (W // 4, H // 4), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    for colour, cx, cy, rx, ry in blobs:
        for _ in range(14):
            ox, oy = rng.gauss(0, rx * 0.35), rng.gauss(0, ry * 0.35)
            r = rng.uniform(0.35, 0.8)
            d.ellipse([(cx + ox - rx * r) / 4, (cy + oy - ry * r) / 4,
                       (cx + ox + rx * r) / 4, (cy + oy + ry * r) / 4],
                      fill=colour)
    layer = layer.resize((W, H)).filter(ImageFilter.GaussianBlur(90))
    img = screen(img, layer, 0.75)
    return stars(img, seed + 7)


def chrome_shape(img, points, stops=CHROME_STOPS, outline=ICE, width=4):
    """Fill a polygon with the banded 80s chrome gradient."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, y0, x1, y1 = int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))
    mask = Image.new("L", (x1 - x0 + 1, y1 - y0 + 1), 0)
    ImageDraw.Draw(mask).polygon([(x - x0, y - y0) for x, y in points], fill=255)
    grad = vgrad(mask.width, mask.height, stops)
    img.paste(grad, (x0, y0), mask)
    if outline:
        ImageDraw.Draw(img).polygon(points, outline=outline, width=width)
    return img


def planet(img, cx, cy, r, stops, ring=False, rim=CYAN):
    if ring:  # back half of the ring, behind the disc
        def back(d):
            for i, c in enumerate([MAGENTA, PINK, ICE, CYAN]):
                rr = r * (1.55 + i * 0.13)
                d.arc([cx - rr, cy - rr * 0.30, cx + rr, cy + rr * 0.30],
                      180, 360, fill=c, width=13)
        img = glow_layer(img, back, 6)
    mask = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, 2 * r, 2 * r], fill=255)
    img.paste(vgrad(2 * r, 2 * r, stops), (int(cx - r), int(cy - r)), mask)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([cx - r * 0.15, cy - r, cx + r * 1.25, cy + r],
              fill=(6, 2, 30, 120))                     # night side
    d.arc([cx - r, cy - r, cx + r, cy + r], 95, 265, fill=rim + (255,), width=6)
    if ring:  # front half of the ring, across the disc
        def front(d2):
            for i, c in enumerate([MAGENTA, PINK, ICE, CYAN]):
                rr = r * (1.55 + i * 0.13)
                d2.arc([cx - rr, cy - rr * 0.30, cx + rr, cy + rr * 0.30],
                       0, 180, fill=c, width=13)
        img = glow_layer(img, front, 5)
    return img


def sigil(img, cx, cy, r, colour=CYAN, inner="star"):
    """A glowing magic circle: rings, radial ticks, inner geometry."""
    def draw(d):
        for rr, wd in [(r, 9), (r * 0.88, 4), (r * 0.62, 5)]:
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                      outline=colour, width=wd)
        for i in range(24):
            a = i * math.pi / 12
            r0 = r * (0.88 if i % 2 else 0.78)
            d.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a),
                    cx + r * math.cos(a), cy + r * math.sin(a)],
                   fill=colour, width=5)
        if inner == "star":
            pts = []
            for i in range(10):
                a = -math.pi / 2 + i * math.pi / 5
                rr = r * 0.60 if i % 2 == 0 else r * 0.25
                pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
            d.polygon(pts, outline=colour, width=6)
        elif inner == "triangle":
            pts = [(cx + r * 0.60 * math.cos(-math.pi / 2 + i * 2 * math.pi / 3),
                    cy + r * 0.60 * math.sin(-math.pi / 2 + i * 2 * math.pi / 3))
                   for i in range(3)]
            d.polygon(pts, outline=colour, width=6)
        d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=ICE)
    img = glow_layer(img, draw, 26, 0.9)   # halo
    img = glow_layer(img, draw, 3)         # crisp core
    return img


def lantern(img, x, y, s):
    """The amber lantern: a bright diamond in a halo. s = half-size."""
    def halo(d):
        d.ellipse([x - s * 4.2, y - s * 4.2, x + s * 4.2, y + s * 4.2],
                  fill=(150, 80, 8))
    img = glow_layer(img, halo, s * 1.6)
    d = ImageDraw.Draw(img)
    d.polygon([(x, y - s * 1.5), (x + s, y), (x, y + s * 1.5), (x - s, y)],
              fill=GOLD, outline=(60, 30, 0), width=3)
    d.ellipse([x - s * 0.42, y - s * 0.42, x + s * 0.42, y + s * 0.42],
              fill=(255, 246, 210))
    return img


def traveller(img, cx, base_y, h, raised=False, eyes=False):
    """Hooded silhouette with cloak, cyan rim light and lantern-staff."""
    hood_cy = base_y - h * 0.86
    hood_r = h * 0.135
    # cloak: a smooth bell from shoulders to a wide hem
    pts = []
    for i in range(25):
        t = i / 24                       # 0 at left hem, 1 at right hem
        ang = math.pi * (1 - t)
        x = cx + math.cos(ang) * h * 0.235
        y = base_y - math.sin(ang) ** 0.55 * h * 0.80
        pts.append((x, y))
    d = ImageDraw.Draw(img)
    d.polygon(pts + [(cx + h * 0.235, base_y), (cx - h * 0.235, base_y)],
              fill=SILHOUETTE)
    d.ellipse([cx - hood_r, hood_cy - hood_r, cx + hood_r, hood_cy + hood_r],
              fill=SILHOUETTE)
    # pointed hood peak
    d.polygon([(cx - hood_r * 0.7, hood_cy - hood_r * 0.55),
               (cx + hood_r * 0.25, hood_cy - hood_r * 1.85),
               (cx + hood_r * 0.8, hood_cy - hood_r * 0.35)], fill=SILHOUETTE)
    # cyan rim light down the left side
    d.arc([cx - hood_r, hood_cy - hood_r, cx + hood_r, hood_cy + hood_r],
          100, 260, fill=CYAN, width=max(3, int(h * 0.012)))
    rim = [(cx - h * 0.235 * math.cos(math.pi * t / 2),
            base_y - h * 0.80 * math.sin(math.pi * t / 2) ** 0.55)
           for t in [i / 12 for i in range(13)]]
    d.line(rim, fill=(60, 190, 230), width=max(3, int(h * 0.010)))
    # magenta sash and amber clasp: the traveller's colours
    d.line([cx - h * 0.13, base_y - h * 0.52, cx + h * 0.15, base_y - h * 0.40],
           fill=MAGENTA, width=max(4, int(h * 0.030)))
    d.ellipse([cx - h * 0.022, base_y - h * 0.665,
               cx + h * 0.022, base_y - h * 0.62], fill=AMBER)
    if eyes:
        for ex in (-0.38, 0.38):
            x, y = cx + ex * hood_r, hood_cy + hood_r * 0.08
            r = max(4.0, h * 0.016)
            img = glow_layer(img, lambda dd, x=x, y=y, r=r:
                             dd.ellipse([x - r * 2.4, y - r * 2.4,
                                         x + r * 2.4, y + r * 2.4],
                                        fill=(160, 90, 10)), r * 1.4)
            ImageDraw.Draw(img).ellipse([x - r, y - r, x + r, y + r],
                                        fill=(255, 214, 110))
    # staff and lantern
    d = ImageDraw.Draw(img)
    if raised:
        hand = (cx + h * 0.17, base_y - h * 0.66)
        top = (cx + h * 0.46, base_y - h * 1.22)
    else:
        hand = (cx + h * 0.20, base_y - h * 0.50)
        top = (cx + h * 0.27, base_y - h * 1.06)
    d.line([hand, (top[0], base_y - h * 0.02)], fill=(24, 16, 44),
           width=max(4, int(h * 0.020)))
    d.line([hand, (top[0], base_y - h * 0.02)], fill=(120, 220, 255),
           width=max(2, int(h * 0.006)))
    img = lantern(img, top[0], top[1], max(13.0, h * 0.062))
    return img, top


def ridge(img, y, colour=(10, 5, 34), edge=CYAN, seed=3, amp=70):
    """Dark foreground ridge with a chrome-lit crest line."""
    rng = random.Random(seed)
    pts = [(0, H)]
    crest = []
    for i in range(13):
        x = W * i / 12
        cy = y + math.sin(i * 1.7 + seed) * amp + rng.uniform(-amp * 0.3, amp * 0.3)
        crest.append((x, cy))
    ImageDraw.Draw(img).polygon(crest + [(W, H), (0, H)], fill=colour)
    img = glow_layer(img, lambda d: d.line(crest, fill=edge, width=7), 8, 0.8)
    ImageDraw.Draw(img).line(crest, fill=ICE, width=3)
    return img, crest


def spaced_text(img, text, cy, size, tracking, stops=CHROME_STOPS):
    """Letter-spaced chrome title, centred, with a soft glow."""
    path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    try:
        font = ImageFont.truetype(path, size)
    except OSError:
        font = ImageFont.load_default()
    probe = ImageDraw.Draw(img)
    widths = [probe.textlength(ch, font=font) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    mask = Image.new("L", (int(total) + 8, int(size * 1.5)), 0)
    md = ImageDraw.Draw(mask)
    x = 4
    for ch, wch in zip(text, widths):
        if ch != " ":
            md.text((x, size * 0.12), ch, font=font, fill=255)
        x += wch + tracking
    x0, y0 = int((W - total) / 2), int(cy - size * 0.6)
    glow = Image.new("RGB", img.size, (0, 0, 0))
    glow.paste((70, 30, 140), (x0, y0), mask)
    img = screen(img, glow.filter(ImageFilter.GaussianBlur(22)), 0.9)
    shadow = Image.new("RGB", img.size, (0, 0, 0))
    shadow.paste((0, 0, 0), (x0, y0), mask)
    img.paste(vgrad(mask.width, mask.height, stops), (x0, y0), mask)
    return img


# ------------------------------------------------------------------- shots
def shot1():
    """Traveller on a chrome ridge under a ringed planet. Title."""
    img = nebula(11, [(0, (8, 4, 40)), (0.45, (40, 10, 92)),
                      (0.75, (110, 20, 120)), (1, (30, 8, 60))],
                 [(MAGENTA, W * 0.78, H * 0.30, 460, 380),
                  ((70, 20, 170), W * 0.15, H * 0.55, 420, 460),
                  ((255, 90, 170), W * 0.45, H * 0.68, 380, 260)])
    img = planet(img, W * 0.50, H * 0.335, 330,
                 [(0, (255, 190, 230)), (0.35, (230, 90, 200)),
                  (0.55, (120, 50, 190)), (0.8, (50, 30, 140)),
                  (1, (24, 16, 80))], ring=True)
    img, _ = ridge(img, H * 0.795, seed=5, amp=46)
    img, _ = traveller(img, W * 0.50, H * 0.822, 430)
    img = spaced_text(img, "ASTRAL AGE", H * 0.915, 118, 34)
    return img


def shot2():
    """Before a towering chrome pyramid gate with a glowing sigil."""
    img = nebula(22, [(0, (6, 4, 38)), (0.6, (34, 12, 88)), (1, (16, 6, 52))],
                 [((80, 30, 180), W * 0.2, H * 0.25, 400, 420),
                  (MAGENTA, W * 0.85, H * 0.5, 340, 420)])
    apex, base_y, half = (W * 0.50, H * 0.10), H * 0.80, W * 0.46
    img = chrome_shape(img, [apex, (W * 0.50, base_y), (W * 0.50 - half, base_y)],
                       stops=[(0, ICE), (0.4, (90, 200, 255)),
                               (0.7, (40, 50, 160)), (1, (20, 16, 90))])
    img = chrome_shape(img, [apex, (W * 0.50 + half, base_y), (W * 0.50, base_y)],
                       stops=[(0, (255, 170, 230)), (0.4, (190, 70, 190)),
                               (0.7, (90, 30, 150)), (1, (34, 14, 80))])
    # dark doorway with amber light spilling out
    door = [(W * 0.50, H * 0.52), (W * 0.63, base_y), (W * 0.37, base_y)]
    ImageDraw.Draw(img).polygon(door, fill=(8, 4, 28))
    img = glow_layer(img, lambda d: d.polygon(
        [(W * 0.50, H * 0.56), (W * 0.585, base_y), (W * 0.415, base_y)],
        fill=(170, 95, 15)), 30, 0.9)
    img = sigil(img, W * 0.50, H * 0.335, 228, colour=GOLD, inner="triangle")
    img, _ = ridge(img, H * 0.815, seed=9, amp=30)
    img, _ = traveller(img, W * 0.50, H * 0.845, 360)
    return img


def shot3():
    """Close hooded figure: shadow face, amber eyes, starfield cloak."""
    img = nebula(33, [(0, (10, 5, 44)), (0.55, (46, 14, 100)), (1, (18, 6, 54))],
                 [(MAGENTA, W * 0.85, H * 0.2, 360, 360),
                  ((40, 90, 200), W * 0.12, H * 0.7, 380, 420)])
    cx, hood_cy, hood_r = W * 0.46, H * 0.40, 330
    # cloak filling the lower frame
    pts = []
    for i in range(25):
        t = i / 24
        ang = math.pi * (1 - t)
        pts.append((cx + math.cos(ang) * W * 0.52,
                    H * 1.02 - math.sin(ang) ** 0.6 * H * 0.52))
    d = ImageDraw.Draw(img)
    d.polygon(pts + [(cx + W * 0.52, H), (cx - W * 0.52, H)], fill=SILHOUETTE)
    d.ellipse([cx - hood_r, hood_cy - hood_r, cx + hood_r, hood_cy + hood_r],
              fill=SILHOUETTE)
    d.polygon([(cx - hood_r * 0.75, hood_cy - hood_r * 0.5),
               (cx + hood_r * 0.1, hood_cy - hood_r * 1.75),
               (cx + hood_r * 0.85, hood_cy - hood_r * 0.3)], fill=SILHOUETTE)
    # starfield inside the cloak
    rng = random.Random(4)
    cloak_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(cloak_mask).polygon(
        pts + [(cx + W * 0.52, H), (cx - W * 0.52, H)], fill=255)
    star_layer = Image.new("RGB", (W, H), (0, 0, 0))
    sd = ImageDraw.Draw(star_layer)
    for _ in range(260):
        x, y = rng.uniform(0, W), rng.uniform(H * 0.5, H)
        r = rng.choice([1.5, 2.2, 3.2])
        sd.ellipse([x - r, y - r, x + r, y + r],
                   fill=rng.choice([ICE, CYAN, GOLD, PINK]))
    img.paste(screen(img, star_layer, 0.85), (0, 0), cloak_mask)
    d = ImageDraw.Draw(img)
    # face void, rim light, amber eyes
    d.ellipse([cx - hood_r * 0.62, hood_cy - hood_r * 0.72,
               cx + hood_r * 0.62, hood_cy + hood_r * 0.78], fill=(2, 1, 10))
    d.arc([cx - hood_r, hood_cy - hood_r, cx + hood_r, hood_cy + hood_r],
          95, 270, fill=CYAN, width=10)
    d.arc([cx - hood_r * 0.62, hood_cy - hood_r * 0.72,
           cx + hood_r * 0.62, hood_cy + hood_r * 0.78],
          100, 255, fill=(255, 120, 215), width=5)
    for ex in (-0.30, 0.30):
        x, y = cx + ex * hood_r, hood_cy - hood_r * 0.05
        img = glow_layer(img, lambda dd, x=x, y=y: dd.ellipse(
            [x - 52, y - 52, x + 52, y + 52], fill=(170, 95, 10)), 30)
        ImageDraw.Draw(img).ellipse([x - 17, y - 17, x + 17, y + 17],
                                    fill=(255, 222, 130))
    # sash, clasp, floating chrome shards
    d = ImageDraw.Draw(img)
    d.line([cx - W * 0.30, H * 0.86, cx + W * 0.34, H * 0.72],
           fill=MAGENTA, width=34)
    d.ellipse([cx - 26, H * 0.665, cx + 26, H * 0.665 + 52], fill=AMBER)
    for sx, sy, s, flip in [(0.13, 0.30, 95, 1), (0.88, 0.42, 130, -1),
                            (0.80, 0.16, 70, 1), (0.16, 0.58, 62, -1)]:
        x, y = W * sx, H * sy
        img = chrome_shape(img, [(x, y - s), (x + flip * s * 0.45, y),
                                 (x, y + s), (x - flip * s * 0.45, y)])
    img = lantern(img, W * 0.845, H * 0.70, 46)
    ImageDraw.Draw(img).line([(W * 0.845, H * 0.70 + 60), (W * 0.88, H)],
                             fill=(120, 220, 255), width=7)
    return img


def shot4():
    """Chrome temple floating over a violet sea of clouds."""
    img = nebula(44, [(0, (12, 6, 52)), (0.5, (58, 20, 116)),
                      (1, (120, 40, 140))],
                 [(MAGENTA, W * 0.5, H * 0.62, 560, 320),
                  ((60, 40, 190), W * 0.15, H * 0.2, 380, 380)])
    img = planet(img, W * 0.82, H * 0.16, 120,
                 [(0, (190, 240, 255)), (0.5, (90, 140, 230)),
                  (1, (30, 30, 110))], ring=False)
    cx, cy = W * 0.50, H * 0.42
    # floating geometric temple: diamond body, spires, glowing core
    img = chrome_shape(img, [(cx, cy - 560), (cx + 365, cy - 70),
                             (cx, cy + 500), (cx - 365, cy - 70)])
    img = chrome_shape(img, [(cx, cy - 560), (cx + 365, cy - 70), (cx, cy - 70)],
                       stops=[(0, (255, 180, 235)), (0.6, (170, 70, 200)),
                               (1, (70, 30, 140))])
    for sx, sh in [(-0.335, 330), (0.335, 330), (-0.19, 230), (0.19, 230)]:
        x = cx + W * sx
        img = chrome_shape(img, [(x, cy - 130 - sh), (x + 58, cy - 40),
                                 (x - 58, cy - 40)])
    img = sigil(img, cx, cy - 70, 175, colour=AMBER, inner="star")
    # violet cloud sea
    rng = random.Random(8)
    layer = Image.new("RGB", (W // 3, H // 3), (0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for _ in range(90):
        x, y = rng.uniform(-60, W / 3 + 60), rng.uniform(H * 0.70 / 3, H / 3)
        r = rng.uniform(30, 95)
        ld.ellipse([x - r, y - r * 0.42, x + r, y + r * 0.42],
                   fill=rng.choice([(90, 40, 160), (150, 60, 180),
                                    (70, 30, 140), (200, 90, 190)]))
    clouds = layer.resize((W, H)).filter(ImageFilter.GaussianBlur(26))
    base = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(base).rectangle([0, H * 0.68, W, H], fill=(52, 20, 104))
    img = Image.composite(screen(base, clouds, 1.0), img,
                          vgrad(W, H, [(0, (0, 0, 0)), (0.66, (0, 0, 0)),
                                       (0.78, (255, 255, 255)),
                                       (1, (255, 255, 255))]).convert("L"))
    # light bridge to the temple, traveller tiny upon it
    start, end = (W * 0.06, H * 0.90), (cx - 70, cy + 395)
    img = glow_layer(img, lambda d: d.line([start, end], fill=CYAN, width=16),
                     14, 0.9)
    ImageDraw.Draw(img).line([start, end], fill=ICE, width=5)
    bx = start[0] + (end[0] - start[0]) * 0.42
    by = start[1] + (end[1] - start[1]) * 0.42
    img, _ = traveller(img, bx, by, 190)
    return img


def shot5():
    """Giant sigil in the sky; the lantern raised, a beam of light."""
    img = nebula(55, [(0, (6, 3, 36)), (0.55, (38, 12, 94)), (1, (20, 8, 58))],
                 [((90, 30, 190), W * 0.5, H * 0.35, 520, 520),
                  (MAGENTA, W * 0.12, H * 0.75, 340, 320)])
    img = sigil(img, W * 0.50, H * 0.34, 470, colour=CYAN, inner="star")
    img, _ = ridge(img, H * 0.835, seed=14, amp=34)
    img, top = traveller(img, W * 0.50, H * 0.865, 470, raised=True)
    # beam from lantern to the sigil's heart
    def beam(d):
        d.polygon([(top[0] - 16, top[1]), (top[0] + 16, top[1]),
                   (W * 0.50 + 60, H * 0.34), (W * 0.50 - 60, H * 0.34)],
                  fill=(190, 120, 25))
    img = glow_layer(img, beam, 26, 0.85)
    ImageDraw.Draw(img).line([top, (W * 0.50, H * 0.34)],
                             fill=(255, 236, 180), width=6)
    img = lantern(img, top[0], top[1], 30)   # re-light over the beam
    return img


def shot6():
    """Crystal forest of chrome obelisks under aurora ribbons."""
    img = nebula(66, [(0, (6, 10, 44)), (0.55, (24, 30, 96)), (1, (14, 8, 52))],
                 [((30, 60, 170), W * 0.8, H * 0.2, 380, 380)])
    # aurora ribbons: layered sine bands
    for band, (colour, y0, amp, phase) in enumerate([
            ((40, 230, 190), 0.16, 90, 0.0), (MAGENTA, 0.24, 110, 1.6),
            ((80, 160, 255), 0.33, 80, 3.1)]):
        layer = Image.new("RGB", (W // 2, H // 2), (0, 0, 0))
        ld = ImageDraw.Draw(layer)
        top_pts, bot_pts = [], []
        for i in range(41):
            x = W * i / 40
            y = H * y0 + math.sin(i / 40 * math.pi * 2.2 + phase) * amp
            top_pts.append((x / 2, y / 2))
            bot_pts.append((x / 2, (y + 150) / 2))
        ld.polygon(top_pts + bot_pts[::-1], fill=colour)
        layer = layer.resize((W, H)).filter(ImageFilter.GaussianBlur(38))
        img = screen(img, layer, 0.55)
    img = stars(img, 71, count=260, ymax=0.55)
    # obelisks, tall at the edges, a path through the middle
    ground = H * 0.86
    for fx, fh, fw in [(0.06, 0.52, 92), (0.20, 0.38, 74), (0.33, 0.30, 60),
                       (0.68, 0.34, 66), (0.82, 0.46, 86), (0.95, 0.58, 100)]:
        x, top = W * fx, ground - H * fh
        img = chrome_shape(img, [(x, top), (x + fw / 2, top + 130),
                                 (x + fw / 2, ground), (x - fw / 2, ground),
                                 (x - fw / 2, top + 130)])
        img = glow_layer(img, lambda d, x=x, top=top: d.ellipse(
            [x - 26, top - 26, x + 26, top + 26], fill=(30, 120, 150)), 18)
    img, _ = ridge(img, H * 0.845, seed=17, amp=22)
    img, _ = traveller(img, W * 0.50, H * 0.878, 400)
    return img


def shot7():
    """Standing on a chrome crescent vessel among the planets."""
    img = nebula(77, [(0, (8, 4, 42)), (0.5, (44, 14, 102)), (1, (22, 8, 62))],
                 [(MAGENTA, W * 0.15, H * 0.3, 380, 420),
                  ((50, 40, 180), W * 0.85, H * 0.65, 400, 420)])
    img = planet(img, W * 0.20, H * 0.17, 150,
                 [(0, (255, 205, 150)), (0.5, (230, 120, 90)),
                  (1, (90, 40, 90))], ring=True)
    img = planet(img, W * 0.84, H * 0.30, 105,
                 [(0, (190, 250, 235)), (0.5, (60, 190, 190)),
                  (1, (24, 60, 120))])
    img = planet(img, W * 0.78, H * 0.78, 190,
                 [(0, (255, 180, 235)), (0.5, (170, 70, 200)),
                  (1, (50, 24, 110))])
    # crescent: chrome disc with an offset bite taken out
    cx, cy, r = W * 0.44, H * 0.58, 430
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    md.ellipse([cx - r * 0.28, cy - r * 1.18, cx + r * 1.35, cy + r * 0.62],
               fill=0)
    img.paste(vgrad(W, H, CHROME_STOPS), (0, 0), mask)
    edge = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(edge).arc([cx - r, cy - r, cx + r, cy + r], 40, 320,
                             fill=CYAN, width=9)
    img = screen(img, edge.filter(ImageFilter.GaussianBlur(7)), 0.9)
    # traveller standing on the crescent's lower horn
    img, _ = traveller(img, cx - r * 0.18, cy + r * 0.86, 380)
    return img


def shot8():
    """Dawn on the opening ridge. The star road opens."""
    img = nebula(88, [(0, (20, 10, 66)), (0.42, (110, 40, 120)),
                      (0.72, (240, 120, 110)), (1, (70, 26, 80))],
                 [((255, 170, 80), W * 0.5, H * 0.62, 560, 340),
                  (MAGENTA, W * 0.85, H * 0.25, 360, 360)])
    img = planet(img, W * 0.50, H * 0.60, 360,
                 [(0, (255, 236, 190)), (0.4, (255, 180, 110)),
                  (0.7, (220, 110, 130)), (1, (110, 50, 120))],
                 ring=True, rim=GOLD)
    img, _ = ridge(img, H * 0.795, seed=5, amp=46, edge=GOLD)
    img, _ = traveller(img, W * 0.50, H * 0.822, 430)
    img = spaced_text(img, "THE STAR ROAD OPENS", H * 0.915, 54, 13,
                      stops=[(0, (255, 250, 230)), (0.5, GOLD),
                             (1, (200, 110, 60))])
    return img


SHOT_BUILDERS = [shot1, shot2, shot3, shot4, shot5, shot6, shot7, shot8]
# (zoom-in?, pan-x, pan-y) per shot: slow, gentle camera moves.
CAMERA = [(True, 0.0, -0.02), (True, 0.0, 0.02), (False, 0.015, 0.0),
          (True, -0.02, 0.0), (False, 0.0, 0.02), (True, 0.02, 0.0),
          (False, -0.015, -0.015), (True, 0.0, -0.02)]


# ------------------------------------------------------------------- audio
def synth_soundtrack(path):
    """Original synth pad: slow chords, soft arpeggio, gentle bass.

    Progression Dm - Bb - F - C, twelve seconds per chord, in the manner
    of an 80s New Age record. Pure standard library: math + wave.
    """
    rate = 32000
    total = rate * DURATION
    chords = [  # (pad notes Hz, bass Hz, arpeggio notes Hz)
        ([146.83, 174.61, 220.00, 293.66], 73.42,
         [587.33, 698.46, 880.00, 1174.66]),
        ([116.54, 146.83, 174.61, 233.08], 58.27,
         [466.16, 587.33, 698.46, 932.33]),
        ([174.61, 220.00, 261.63, 349.23], 87.31,
         [698.46, 880.00, 1046.50, 1396.91]),
        ([130.81, 164.81, 196.00, 261.63], 65.41,
         [523.25, 659.25, 783.99, 1046.50]),
    ]
    chord_len = total // len(chords)
    samples = [0.0] * total

    def envelope(t, length, attack, release):
        if t < attack:
            return 0.5 - 0.5 * math.cos(math.pi * t / attack)
        if t > length - release:
            return 0.5 - 0.5 * math.cos(math.pi * (length - t) / release)
        return 1.0

    for ci, (pad, bass, arp) in enumerate(chords):
        start = ci * chord_len
        # pad + bass, with a slow filter-like swell on the harmonics
        for n in range(chord_len):
            t = n / rate
            env = envelope(t, chord_len / rate, 3.0, 3.0)
            swell = 0.75 + 0.25 * math.sin(2 * math.pi * 0.05 * t + ci)
            v = 0.0
            for f in pad:
                v += math.sin(2 * math.pi * f * t)
                v += 0.35 * swell * math.sin(2 * math.pi * f * 2 * t + 0.4)
            v = v / len(pad) * 0.30
            v += 0.22 * math.sin(2 * math.pi * bass * t)
            v += 0.06 * math.sin(2 * math.pi * bass * 2 * t)
            samples[start + n] += v * env
        # soft arpeggio: one bell-like note every 0.75 s, pentatonic feel
        step = int(rate * 0.75)
        pattern = [0, 1, 2, 3, 2, 1, 2, 3, 0, 2, 1, 2, 3, 2, 1, 0]
        for k, idx in enumerate(pattern):
            f = arp[idx]
            off = start + k * step
            length = min(int(rate * 1.6), total - off)
            for n in range(length):
                t = n / rate
                decay = math.exp(-2.6 * t)
                bell = (math.sin(2 * math.pi * f * t)
                        + 0.4 * math.sin(2 * math.pi * f * 2 * t)
                        + 0.15 * math.sin(2 * math.pi * f * 3 * t))
                samples[off + n] += 0.13 * decay * bell
    # gentle master fade and soft clipping
    fade = rate * 2
    frames = bytearray()
    for i, v in enumerate(samples):
        if i < fade:
            v *= i / fade
        elif i > total - fade:
            v *= (total - i) / fade
        v = math.tanh(v * 1.15) * 0.82
        frames += struct.pack("<h", int(v * 32767))
    with wave.open(path, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(frames))


# ------------------------------------------------------------------- video
def encode(shots, audio_path, out_path):
    """Pipe zoom/pan frames to ffmpeg; H.264 + AAC, faststart."""
    cmd = ["ffmpeg", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
           "-i", audio_path,
           "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-crf", "19", "-preset", "medium",
           "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart", "-shortest", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    frames_per_shot = FPS * SHOT_SECONDS
    for shot, (zoom_in, pan_x, pan_y) in zip(shots, CAMERA):
        for f in range(frames_per_shot):
            t = f / (frames_per_shot - 1)
            ease = t * t * (3 - 2 * t)              # smoothstep
            frac = 1.0 - 0.11 * ease if zoom_in else 0.89 + 0.11 * ease
            cw, ch = W * frac, H * frac
            cx = W / 2 + pan_x * W * (ease - 0.5)
            cy = H / 2 + pan_y * H * (ease - 0.5)
            box = (int(cx - cw / 2), int(cy - ch / 2),
                   int(cx + cw / 2), int(cy + ch / 2))
            frame = shot.crop(box).resize((OUT_W, OUT_H), Image.LANCZOS)
            proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg encode failed")


def make_keyframes(video_path, out_path):
    """The official sheet: 8 stills at (i+0.5)/8, tiled 4x2."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", video_path],
        capture_output=True, text=True, check=True)
    duration = float(probe.stdout.strip())
    tmp = tempfile.mkdtemp(prefix="astral-stills-")
    stills = []
    for i in range(8):
        still = os.path.join(tmp, f"still-{i}.png")
        stills.append(still)
        subprocess.run(
            ["ffmpeg", "-y", "-ss", str((i + 0.5) * duration / 8),
             "-i", video_path, "-frames:v", "1",
             "-vf", "scale=248:441:force_original_aspect_ratio=decrease,"
                    "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
             still],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for quality in ("3", "8"):
        subprocess.run(
            ["ffmpeg", "-y", "-i", os.path.join(tmp, "still-%d.png"),
             "-filter_complex", "tile=4x2:padding=4:color=black",
             "-frames:v", "1", "-q:v", quality, out_path],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.getsize(out_path) < 1024 * 1024:
            break
    for still in stills:
        os.remove(still)
    os.rmdir(tmp)


def main():
    shots = [build() for build in SHOT_BUILDERS]
    video_path = os.path.join(HERE, "video.mp4")
    with tempfile.TemporaryDirectory(prefix="astral-audio-") as tmp:
        audio_path = os.path.join(tmp, "soundtrack.wav")
        synth_soundtrack(audio_path)
        encode(shots, audio_path, video_path)
    make_keyframes(video_path, os.path.join(HERE, "keyframes.jpg"))
    print("wrote", video_path)
    print("wrote", os.path.join(HERE, "keyframes.jpg"))


if __name__ == "__main__":
    main()
