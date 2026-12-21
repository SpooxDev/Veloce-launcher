# -*- coding: utf-8 -*-
"""Procedural pixel-art wallpapers for Veloce Launcher.

Usage: py tools/make_backgrounds.py
Outputs assets/bg_<name>.jpg (1440x810, upscaled 3x from 480x270 pixel canvas).
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

W, H = 480, 270
OUT_SCALE = 3
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def vgrad(w: int, h: int, stops: list[tuple[float, tuple[int, int, int]]]) -> Image.Image:
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= t <= p1:
                k = (t - p0) / max(1e-6, p1 - p0)
                # banded interpolation for a painted pixel look
                k = round(k * 6) / 6
                col = tuple(int(c0[j] + (c1[j] - c0[j]) * k) for j in range(3))
                for x in range(w):
                    px[x, y] = col
                break
    return img


def glow(img: Image.Image, box: tuple[int, int, int, int], color: tuple[int, int, int], radius: int = 18, alpha: int = 140) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse(box, fill=color + (alpha,))
    layer = layer.filter(ImageFilter.GaussianBlur(radius))
    base = img.convert("RGBA")
    base.alpha_composite(layer)
    img.paste(base.convert("RGB"))


def stars(d: ImageDraw.ImageDraw, rng: random.Random, count: int, max_y: int, colors=((255, 255, 255), (200, 220, 255), (255, 240, 200)), big: int = 14) -> None:
    for _ in range(count):
        x = rng.randrange(0, W)
        y = rng.randrange(0, max_y)
        c = rng.choice(colors)
        s = 2 if rng.random() < 0.08 else 1
        d.rectangle([x, y, x + s - 1, y + s - 1], fill=c)
    for _ in range(big):
        x = rng.randrange(4, W - 6)
        y = rng.randrange(4, max_y - 8)
        d.rectangle([x, y, x + 1, y + 1], fill=(255, 255, 255))
        d.point([(x - 2, y), (x + 3, y), (x, y - 2), (x, y + 3)], fill=(220, 230, 255))


def block_cloud(d: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, color: tuple[int, int, int], shade: tuple[int, int, int] | None = None) -> None:
    shade = shade or tuple(max(0, c - 28) for c in color)
    d.rectangle([x + 6, y, x + w - 10, y + h], fill=color)
    d.rectangle([x, y + h // 2, x + w, y + h], fill=color)
    d.rectangle([x, y + h, x + w, y + h + 2], fill=shade)


def block_tree(d: ImageDraw.ImageDraw, rng: random.Random, cx: int, ground: int, trunk_h: int, crown: int, leaf: tuple[int, int, int], trunk=(74, 52, 34)) -> None:
    light = tuple(min(255, c + 26) for c in leaf)
    dark = tuple(max(0, c - 30) for c in leaf)
    tw = max(6, crown // 4)
    d.rectangle([cx - tw // 2, ground - trunk_h, cx + tw // 2 - 1, ground], fill=trunk)
    d.rectangle([cx - tw // 2, ground - trunk_h, cx - tw // 2 + 1, ground], fill=tuple(min(255, c + 22) for c in trunk))
    top = ground - trunk_h - crown + 6
    for i, wfrac in enumerate((0.55, 0.85, 1.0, 0.9, 0.65)):
        y0 = top + i * (crown // 6)
        ww = int(crown * wfrac)
        x0 = cx - ww // 2 + rng.randint(-2, 2)
        d.rectangle([x0, y0, x0 + ww, y0 + crown // 6 + 1], fill=leaf)
        d.rectangle([x0 + 2, y0, x0 + max(4, ww // 3), y0 + 2], fill=light)
        d.rectangle([x0 + ww - 6, y0 + crown // 6 - 1, x0 + ww, y0 + crown // 6 + 1], fill=dark)
    # leaf texture blocks
    for _ in range(crown // 3):
        lx = cx + rng.randint(-crown // 2, crown // 2 - 3)
        ly = top + rng.randint(0, crown - 8)
        d.rectangle([lx, ly, lx + 2, ly + 1], fill=rng.choice((light, dark, leaf)))


def save(img: Image.Image, name: str) -> None:
    out = img.resize((W * OUT_SCALE, H * OUT_SCALE), Image.NEAREST)
    # crop to 1280x720 from the 1440x810 canvas
    left = (out.width - 1280) // 2
    top = (out.height - 720) // 2
    out = out.crop((left, top, left + 1280, top + 720))
    path = ASSETS / f"bg_{name}.jpg"
    out.save(path, "JPEG", quality=92, optimize=True)
    print("saved", path.name, path.stat().st_size // 1024, "KB")


# ---------------------------------------------------------------- scenes

def scene_forest() -> Image.Image:
    rng = random.Random(11)
    img = vgrad(W, H, [(0.0, (255, 196, 110)), (0.35, (255, 170, 96)), (0.62, (196, 128, 96)), (1.0, (48, 64, 48))])
    d = ImageDraw.Draw(img)
    # sun
    glow(img, (300, 28, 420, 148), (255, 214, 130), 26, 170)
    d = ImageDraw.Draw(img)
    d.rectangle([338, 52, 382, 96], fill=(255, 240, 176))
    d.rectangle([346, 44, 374, 104], fill=(255, 240, 176))
    d.rectangle([330, 60, 390, 88], fill=(255, 240, 176))
    for (x, y, w, h) in ((60, 40, 90, 12), (170, 70, 60, 9), (390, 120, 70, 10), (20, 110, 50, 8)):
        block_cloud(d, x, y, w, h, (255, 206, 158), (226, 156, 116))
    # far mountains
    for (x0, peak, base, col) in ((0, 120, 190, (118, 98, 120)), (70, 96, 190, (128, 104, 126)), (150, 132, 190, (108, 92, 114))):
        for i in range(peak, base):
            half = int((i - peak) * 1.8) + 4
            d.rectangle([x0 + 60 - half, i, x0 + 60 + half, i], fill=col)
    # mid hill
    for x in range(W):
        y = 172 + int(14 * math.sin(x / 70.0)) + int(6 * math.sin(x / 23.0))
        d.rectangle([x, y, x, H], fill=(86, 112, 62))
    # river
    d.polygon([(0, 226), (150, 208), (250, 216), (480, 204), (480, 222), (250, 228), (140, 222), (0, 240)], fill=(92, 142, 170))
    d.polygon([(0, 230), (150, 213), (250, 220), (480, 208), (480, 214), (250, 225), (150, 218), (0, 236)], fill=(142, 190, 206))
    for _ in range(18):
        x = rng.randrange(0, W - 20)
        y = rng.randrange(212, 234)
        d.rectangle([x, y, x + rng.randrange(8, 22), y + 1], fill=(196, 224, 230))
    # near ground
    d.rectangle([0, 236, W, H], fill=(64, 92, 48))
    d.rectangle([0, 236, W, 240], fill=(110, 148, 70))
    for _ in range(50):
        x = rng.randrange(0, W)
        y = rng.randrange(242, H - 6)
        d.rectangle([x, y, x + rng.randrange(2, 9), y + rng.randrange(2, 6)], fill=(52, 78, 40))
    # trees
    for (cx, ground, th, cr, leaf) in ((50, 240, 46, 74, (54, 120, 58)), (122, 232, 34, 56, (70, 138, 62)), (398, 244, 54, 92, (44, 104, 54)), (318, 234, 28, 46, (84, 150, 66)), (452, 238, 36, 60, (58, 126, 62))):
        block_tree(d, rng, cx, ground, th, cr, leaf)
    # grass tufts on top
    for _ in range(70):
        x = rng.randrange(0, W)
        y = rng.randrange(244, 250)
        d.rectangle([x, y - rng.randrange(2, 6), x + 2, y], fill=(122, 166, 78))
    return img


def scene_cherry() -> Image.Image:
    rng = random.Random(23)
    img = vgrad(W, H, [(0.0, (58, 40, 96)), (0.3, (150, 86, 130)), (0.55, (240, 150, 140)), (0.78, (255, 204, 156)), (1.0, (120, 96, 120))])
    glow(img, (150, 120, 330, 300), (255, 220, 170), 30, 180)
    d = ImageDraw.Draw(img)
    d.rectangle([214, 158, 266, 210], fill=(255, 236, 196))
    d.rectangle([224, 150, 256, 218], fill=(255, 236, 196))
    for (x, y, w, h) in ((40, 48, 100, 12), (300, 70, 110, 11), (180, 34, 70, 9), (400, 130, 60, 9)):
        block_cloud(d, x, y, w, h, (255, 190, 176), (214, 134, 136))
    # far mountains
    for (x0, peak, base, col) in ((30, 144, 214, (176, 122, 148)), (140, 118, 214, (158, 108, 138)), (330, 134, 214, (170, 118, 144))):
        for i in range(peak, base):
            half = int((i - peak) * 2.1) + 4
            d.rectangle([x0 + 64 - half, i, x0 + 64 + half, i], fill=col)
        for i in range(peak, peak + 16):
            half = int((i - peak) * 1.1) + 2
            d.rectangle([x0 + 64 - half, i, x0 + 64 + half, i], fill=(250, 232, 240))
    # pagoda silhouette on hill
    def pagoda(cx, ground):
        col = (44, 30, 48)
        for i, (w, y) in enumerate(((56, ground - 10), (44, ground - 26), (32, ground - 42), (20, ground - 58))):
            d.rectangle([cx - w // 2, y, cx + w // 2, y + 10], fill=(52, 34, 54))
            d.rectangle([cx - w // 2 - 6, y - 4, cx + w // 2 + 6, y], fill=col)
            d.rectangle([cx - w // 4, y + 10, cx + w // 4 - 1, y + 16], fill=(168, 110, 96) if i % 2 else (60, 38, 60))
        d.rectangle([cx - 2, ground - 70, cx + 1, ground - 58], fill=col)
    for x in range(W):
        y = 198 + int(10 * math.sin(x / 62.0 + 1.2)) + int(5 * math.sin(x / 19.0))
        d.rectangle([x, y, x, H], fill=(92, 58, 92))
    pagoda(108, 196)
    # mist bands
    for (y, h, a) in ((206, 8, 60), (220, 10, 80), (236, 12, 96)):
        layer = Image.new("RGBA", (W, h), (255, 214, 220, a))
        img.paste(Image.alpha_composite(img.crop((0, y, W, y + h)).convert("RGBA"), layer).convert("RGB"), (0, y))
    d = ImageDraw.Draw(img)
    # foreground hill
    for x in range(W):
        y = 232 + int(6 * math.sin(x / 50.0))
        d.rectangle([x, y, x, H], fill=(74, 44, 78))
    # cherry trees
    for (cx, ground, th, cr) in ((46, 240, 40, 84), (156, 236, 30, 62), (386, 242, 44, 92), (300, 236, 26, 52), (446, 240, 30, 60)):
        block_tree(d, rng, cx, ground, th, cr, (242, 150, 176), trunk=(72, 42, 56))
        for _ in range(26):
            px = cx + rng.randint(-cr // 2 - 8, cr // 2 + 8)
            py = ground - th - cr + rng.randint(0, cr + 12)
            d.rectangle([px, py, px + 1, py + 1], fill=rng.choice(((255, 196, 214), (255, 226, 236), (226, 124, 160))))
    # petals in the air
    for _ in range(70):
        x = rng.randrange(0, W)
        y = rng.randrange(120, H - 10)
        d.rectangle([x, y, x + 1, y + 1], fill=rng.choice(((255, 204, 220), (255, 176, 200), (255, 230, 240))))
    return img


def scene_night() -> Image.Image:
    rng = random.Random(37)
    img = vgrad(W, H, [(0.0, (6, 10, 30)), (0.35, (10, 22, 54)), (0.62, (20, 44, 80)), (0.8, (14, 30, 52)), (1.0, (6, 12, 24))])
    # aurora
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for k, (base, amp, col) in enumerate(((70, 26, (60, 220, 160)), (92, 20, (60, 160, 230)), (56, 18, (120, 100, 240)))):
        for x in range(0, W, 2):
            y = base + int(amp * math.sin(x / 58.0 + k * 1.3)) + int(7 * math.sin(x / 17.0 + k))
            ld.rectangle([x, y - 18, x + 2, y + 16], fill=col + (34,))
    layer = layer.filter(ImageFilter.GaussianBlur(5))
    base = img.convert("RGBA")
    base.alpha_composite(layer)
    img.paste(base.convert("RGB"))
    d = ImageDraw.Draw(img)
    stars(d, rng, 170, 150)
    # square moon
    glow(img, (326, 26, 434, 134), (190, 214, 255), 24, 110)
    d = ImageDraw.Draw(img)
    d.rectangle([362, 46, 402, 86], fill=(226, 236, 252))
    d.rectangle([362, 46, 402, 50], fill=(248, 252, 255))
    d.rectangle([370, 58, 380, 66], fill=(196, 210, 232))
    d.rectangle([388, 72, 398, 82], fill=(196, 210, 232))
    d.rectangle([380, 50, 386, 56], fill=(206, 220, 240))
    for (x, y, w, h) in ((30, 60, 86, 9), (150, 100, 66, 8), (250, 120, 80, 8), (400, 150, 50, 7)):
        block_cloud(d, x, y, w, h, (36, 52, 86), (22, 34, 60))
    # far mountains
    for (x0, peak, base_y, col) in ((20, 118, 182, (18, 34, 60)), (160, 104, 182, (22, 40, 68)), (320, 124, 182, (16, 30, 56))):
        for i in range(peak, base_y):
            half = int((i - peak) * 2.0) + 4
            d.rectangle([x0 + 64 - half, i, x0 + 64 + half, i], fill=col)
            if i < peak + 12 and half > 6:
                d.rectangle([x0 + 64 - half, i, x0 + 64 + half - 10, i], fill=(60, 84, 116))
    # lake
    d.rectangle([0, 182, W, H], fill=(8, 20, 40))
    for y in range(184, H, 3):
        a = (y - 182) / (H - 182)
        for _ in range(8):
            x = rng.randrange(0, W - 30)
            w = rng.randrange(6, 30)
            col = (int(14 + 60 * (1 - a)), int(34 + 80 * (1 - a)), int(64 + 80 * (1 - a)))
            d.rectangle([x, y, x + w, y + 1], fill=col)
    # moon reflection
    for y in range(186, 250, 4):
        w = rng.randrange(16, 44)
        d.rectangle([382 - w // 2, y, 382 + w // 2, y + 1], fill=(150, 184, 232))
    # near shore
    for x in range(W):
        y = 226 + int(5 * math.sin(x / 44.0 + 0.4))
        d.rectangle([x, y, x, H], fill=(8, 14, 26))
    # spruce trees silhouettes
    for (cx, base_y, hgt) in ((40, 236, 74), (92, 232, 52), (150, 234, 64), (330, 236, 58), (446, 238, 80), (400, 234, 44)):
        d.rectangle([cx - 2, base_y - 12, cx + 2, base_y], fill=(10, 16, 24))
        for i in range(5):
            w = int((i + 1) * hgt * 0.13)
            y = base_y - 10 - i * (hgt // 6)
            d.polygon([(cx, y - hgt // 4 - 2), (cx - w, y), (cx + w, y)], fill=(12, 30, 34))
            d.polygon([(cx, y - hgt // 4 - 2), (cx - w, y), (cx, y)], fill=(18, 44, 48))
    # cozy lit cabin
    d.rectangle([214, 214, 262, 236], fill=(30, 22, 26))
    d.polygon([(206, 214), (238, 196), (270, 214)], fill=(44, 28, 30))
    d.rectangle([226, 220, 236, 230], fill=(255, 196, 96))
    d.rectangle([246, 220, 256, 230], fill=(255, 176, 80))
    glow(img, (214, 206, 272, 244), (255, 170, 70), 12, 110)
    d = ImageDraw.Draw(img)
    d.rectangle([226, 220, 236, 230], fill=(255, 214, 120))
    d.rectangle([246, 220, 256, 230], fill=(255, 190, 96))
    return img


def scene_snow() -> Image.Image:
    rng = random.Random(53)
    img = vgrad(W, H, [(0.0, (26, 46, 84)), (0.35, (62, 102, 148)), (0.62, (148, 186, 214)), (0.82, (226, 236, 244)), (1.0, (176, 198, 222))])
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for k, (base, amp, col) in enumerate(((54, 18, (90, 220, 190)), (74, 14, (130, 190, 250)), (40, 12, (170, 130, 250)))):
        for x in range(0, W, 2):
            y = base + int(amp * math.sin(x / 70.0 + k * 1.4))
            ld.rectangle([x, y - 12, x + 2, y + 9], fill=col + (40,))
    layer = layer.filter(ImageFilter.GaussianBlur(5))
    base = img.convert("RGBA")
    base.alpha_composite(layer)
    img.paste(base.convert("RGB"))
    d = ImageDraw.Draw(img)
    d.rectangle([64, 62, 88, 86], fill=(236, 242, 250))
    d.rectangle([72, 54, 82, 94], fill=(236, 242, 250))
    # mountains
    peaks = [(60, 92, 230, (86, 110, 146), (236, 242, 250)), (200, 62, 230, (74, 98, 134), (244, 248, 255)), (360, 86, 230, (92, 116, 150), (232, 240, 250))]
    for (cx, peak, base_y, col, snow) in peaks:
        for i in range(peak, base_y):
            half = int((i - peak) * 1.9) + 4
            d.rectangle([cx - half, i, cx + half, i], fill=col)
            if i < peak + 36:
                edge = half - int((i - peak) * 0.5) - 4
                d.rectangle([cx - edge, i, cx + edge, i], fill=snow)
                d.rectangle([cx + edge // 3, i, cx + edge, i], fill=(176, 196, 224))
    # snow hills
    for x in range(W):
        y = 190 + int(12 * math.sin(x / 66.0 + 0.8)) + int(4 * math.sin(x / 21.0))
        d.rectangle([x, y, x, H], fill=(226, 236, 246))
        y2 = 214 + int(9 * math.sin(x / 54.0 + 2.2))
        if y2 > y:
            d.rectangle([x, y2, x, H], fill=(246, 250, 255))
    # frozen lake
    d.ellipse([120, 226, 380, 270], fill=(150, 196, 226))
    d.ellipse([150, 232, 350, 262], fill=(184, 216, 238))
    for _ in range(14):
        x = rng.randrange(150, 330)
        y = rng.randrange(236, 258)
        d.rectangle([x, y, x + rng.randrange(10, 28), y + 1], fill=(232, 244, 252))
    # spruces
    for (cx, base_y, hgt) in ((34, 240, 92), (74, 228, 60), (420, 244, 100), (380, 232, 58), (452, 232, 52), (110, 226, 40)):
        d.rectangle([cx - 3, base_y - 10, cx + 3, base_y], fill=(52, 38, 34))
        for i in range(5):
            w = int((i + 1) * hgt * 0.15)
            y = base_y - 8 - i * (hgt // 6)
            d.polygon([(cx, y - hgt // 4), (cx - w, y), (cx + w, y)], fill=(24, 74, 66))
            d.polygon([(cx, y - hgt // 4), (cx - w, y), (cx, y)], fill=(34, 96, 82))
            if w > 8:
                d.rectangle([cx - w + 4, y - 3, cx - 3, y - 1], fill=(236, 244, 250))
            if w > 8:
                d.rectangle([cx + 3, y - 4, cx + w - 4, y - 2], fill=(226, 238, 248))
    # snowflakes
    for _ in range(120):
        x = rng.randrange(0, W)
        y = rng.randrange(0, H)
        s = rng.choice((1, 1, 2))
        d.rectangle([x, y, x + s - 1, y + s - 1], fill=(244, 250, 255))
    return img


def scene_cave() -> Image.Image:
    rng = random.Random(67)
    img = vgrad(W, H, [(0.0, (8, 10, 18)), (0.4, (16, 20, 34)), (0.7, (28, 26, 44)), (1.0, (12, 10, 16))])
    d = ImageDraw.Draw(img)
    glow(img, (140, 196, 380, 280), (255, 130, 40), 30, 190)
    glow(img, (40, 150, 150, 260), (140, 90, 240), 26, 120)
    d = ImageDraw.Draw(img)
    # rock walls frames
    for x in range(W):
        top_h = 20 + int(18 * math.sin(x / 33.0) + 10 * math.sin(x / 11.0))
        d.rectangle([x, 0, x, top_h], fill=(16, 18, 28))
        if (x // 12) % 3 == 0:
            d.rectangle([x, top_h, x, top_h + 6], fill=(22, 24, 36))
    for x in range(0, W):
        if (x // 16) % 4 == 0:
            bot_h = 26 + int(18 * math.sin(x / 27.0 + 1.0))
            d.rectangle([x, H - bot_h, x + 15, H], fill=(14, 14, 22))
    # stalactites
    for _ in range(26):
        x = rng.randrange(6, W - 8)
        ln = rng.randrange(12, 56)
        w = rng.randrange(4, 10)
        top = 14 + int(12 * math.sin(x / 33.0))
        d.polygon([(x - w // 2, top), (x + w // 2, top), (x + w // 4, top + ln), (x - w // 4, top + ln)], fill=(28, 30, 46))
        d.polygon([(x - w // 2, top), (x, top), (x - 1, top + ln - 2), (x - w // 4, top + ln)], fill=(40, 42, 62))
    # stalagmites
    for _ in range(14):
        x = rng.randrange(10, W - 10)
        ln = rng.randrange(16, 50)
        w = rng.randrange(6, 14)
        d.polygon([(x - w // 2, H), (x + w // 2, H), (x + 1, H - ln)], fill=(26, 24, 38))
    # lava pool + falls
    d.rectangle([0, 244, W, H], fill=(120, 40, 16))
    for y in range(244, H, 2):
        for _ in range(8):
            x = rng.randrange(0, W - 40)
            w = rng.randrange(14, 50)
            col = rng.choice(((255, 150, 44), (255, 190, 70), (232, 96, 30)))
            d.rectangle([x, y, x + w, y + 1], fill=col)
    for (x, w, h, y0) in ((212, 8, 86, 120), (404, 6, 64, 150)):
        d.rectangle([x, y0, x + w, y0 + h], fill=(255, 140, 40))
        d.rectangle([x + 1, y0, x + w // 2, y0 + h], fill=(255, 206, 96))
        d.rectangle([x - 2, y0 + h, x + w + 2, y0 + h + 3], fill=(255, 170, 60))
    # amethyst geodes clusters
    for (cx, cy, col) in ((92, 214, (176, 120, 255)), (132, 232, (140, 96, 236)), (74, 238, (206, 160, 255))):
        for i, (w, h) in enumerate(((14, 30), (8, 46), (20, 20))):
            x0 = cx + i * 14 - 10
            d.polygon([(x0, cy), (x0 + w, cy), (x0 + w // 2 + 2, cy - h), (x0 + w // 2 - 2, cy - h)], fill=col)
            d.polygon([(x0, cy), (x0 + w // 2, cy), (x0 + w // 2 - 1, cy - h), (x0 + w // 2 - 2, cy - h)], fill=tuple(min(255, c + 30) for c in col))
    # mine rails
    for i in range(12):
        x = 250 + i * 16
        y = 244 + int(i * 1.4)
        d.rectangle([x, y, x + 2, y + 8], fill=(96, 72, 50))
    d.line([(250, 246), (436, 262)], fill=(150, 150, 160), width=2)
    d.line([(250, 250), (436, 266)], fill=(110, 110, 124), width=2)
    # chest hint
    d.rectangle([292, 226, 312, 244], fill=(146, 96, 44))
    d.rectangle([292, 226, 312, 231], fill=(176, 122, 60))
    d.rectangle([300, 233, 304, 238], fill=(232, 210, 120))
    # glowing particles
    for _ in range(30):
        x = rng.randrange(0, W)
        y = rng.randrange(80, 240)
        d.rectangle([x, y, x + 1, y + 1], fill=rng.choice(((255, 180, 90), (190, 150, 255), (255, 220, 150))))
    return img


def scene_nether() -> Image.Image:
    rng = random.Random(71)
    img = vgrad(W, H, [(0.0, (30, 8, 14)), (0.3, (72, 16, 20)), (0.55, (140, 34, 24)), (0.78, (214, 80, 30)), (1.0, (255, 160, 50))])
    glow(img, (90, 120, 390, 300), (255, 140, 50), 36, 190)
    d = ImageDraw.Draw(img)
    # distant fortress
    col = (34, 12, 18)
    d.rectangle([40, 110, 150, 190], fill=col)
    d.rectangle([56, 92, 74, 190], fill=col)
    d.rectangle([116, 92, 134, 190], fill=col)
    for x in range(40, 152, 14):
        d.rectangle([x, 102, x + 7, 110], fill=col)
    d.rectangle([150, 140, 330, 150], fill=col)
    d.rectangle([150, 152, 330, 156], fill=(70, 24, 24))
    for x in range(160, 330, 24):
        d.rectangle([x, 150, x + 5, 170], fill=col)
    # big crimson fungi silhouettes
    for (cx, base_y, hgt, cap) in ((60, 250, 96, 78), (130, 240, 60, 50), (410, 250, 104, 86), (340, 244, 56, 48)):
        d.rectangle([cx - 5, base_y - hgt, cx + 5, base_y], fill=(48, 14, 20))
        d.rectangle([cx - 5, base_y - hgt, cx - 1, base_y], fill=(76, 22, 26))
        for i, wfr in enumerate((0.5, 0.86, 1.0, 0.8)):
            w = int(cap * wfr)
            y0 = base_y - hgt - 26 + i * 9
            d.rectangle([cx - w // 2, y0, cx + w // 2, y0 + 10], fill=(104, 20, 30))
            d.rectangle([cx - w // 2, y0, cx + w // 2, y0 + 2], fill=(160, 40, 46))
        for _ in range(10):
            x = cx + rng.randint(-cap // 2, cap // 2 - 3)
            y = base_y - hgt - 26 + rng.randint(0, 28)
            d.rectangle([x, y, x + 2, y + 2], fill=(226, 96, 80))
    # lava sea
    d.rectangle([0, 232, W, H], fill=(220, 90, 30))
    for y in range(232, H, 2):
        for _ in range(9):
            x = rng.randrange(0, W - 40)
            w = rng.randrange(10, 46)
            d.rectangle([x, y, x + w, y + 1], fill=rng.choice(((255, 180, 60), (255, 214, 110), (244, 120, 40))))
    # obsidian pillars / basalt columns
    for (cx, w, hgt) in ((200, 18, 70), (228, 12, 46), (262, 22, 84), (300, 12, 40), (462, 16, 60)):
        d.rectangle([cx, 246 - hgt, cx + w, 246], fill=(28, 16, 26))
        d.rectangle([cx, 246 - hgt, cx + 3, 246], fill=(64, 36, 54))
        d.rectangle([cx, 246 - hgt, cx + w, 246 - hgt + 3], fill=(88, 52, 76))
    # embers
    for _ in range(90):
        x = rng.randrange(0, W)
        y = rng.randrange(0, 240)
        d.rectangle([x, y, x + 1, y + 1], fill=rng.choice(((255, 190, 90), (255, 130, 50), (255, 226, 160))))
    return img


def scene_end() -> Image.Image:
    rng = random.Random(83)
    img = vgrad(W, H, [(0.0, (8, 4, 20)), (0.35, (22, 10, 46)), (0.65, (44, 20, 78)), (1.0, (12, 6, 26))])
    # nebula
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for _ in range(22):
        x = rng.randrange(0, W)
        y = rng.randrange(0, 170)
        r = rng.randrange(20, 70)
        col = rng.choice(((110, 60, 200), (60, 80, 200), (160, 70, 190), (70, 40, 130)))
        ld.ellipse([x - r, y - r // 2, x + r, y + r // 2], fill=col + (34,))
    layer = layer.filter(ImageFilter.GaussianBlur(14))
    base = img.convert("RGBA")
    base.alpha_composite(layer)
    img.paste(base.convert("RGB"))
    d = ImageDraw.Draw(img)
    stars(d, rng, 200, 190, colors=((255, 255, 255), (220, 200, 255), (190, 210, 255)))
    # square sun/moon
    d.rectangle([382, 44, 410, 72], fill=(236, 220, 255))
    glow(img, (370, 32, 422, 84), (190, 150, 255), 18, 110)
    d = ImageDraw.Draw(img)
    d.rectangle([382, 44, 410, 72], fill=(244, 234, 255))

    def end_island(cx: int, top: int, w: int, depth: int) -> None:
        half = w // 2
        d.rectangle([cx - half, top, cx + half, top + 8], fill=(226, 222, 150))
        d.rectangle([cx - half + 4, top - 4, cx + half - 4, top], fill=(240, 236, 168))
        d.rectangle([cx - half, top + 8, cx - half + 6, top + 12], fill=(196, 190, 120))
        # stepped underside
        steps = 6
        for i in range(steps):
            ww = int(half * 2 * (1 - (i + 1) / (steps + 1.2)))
            yy = top + 10 + i * (depth // steps)
            d.rectangle([cx - ww // 2, yy, cx + ww // 2, yy + depth // steps], fill=(180 + (i % 2) * 10, 170, 104))
        d.rectangle([cx - half, top + 8, cx - half + 8, top + 14], fill=(166, 160, 98))

    end_island(110, 168, 150, 70)
    end_island(360, 150, 190, 86)
    end_island(250, 210, 110, 50)
    end_island(36, 112, 56, 34)
    # obsidian towers
    for (cx, top, base_y, w) in ((64, 84, 170, 14), (420, 74, 156, 16), (470, 96, 158, 12), (150, 110, 170, 10)):
        d.rectangle([cx, top, cx + w, base_y], fill=(20, 12, 30))
        d.rectangle([cx, top, cx + 3, base_y], fill=(52, 34, 76))
        d.rectangle([cx - 2, top - 3, cx + w + 2, top + 1], fill=(36, 22, 54))
        d.rectangle([cx + w // 2 - 3, top - 12, cx + w // 2 + 3, top - 3], fill=(236, 120, 220))
        glow(img, (cx - 14, top - 26, cx + w + 12, top + 4), (230, 120, 230), 8, 130)
        d = ImageDraw.Draw(img)
        d.rectangle([cx + w // 2 - 3, top - 11, cx + w // 2 + 3, top - 3], fill=(250, 170, 240))
    # end city on right island
    col = (126, 86, 170)
    d.rectangle([352, 118, 386, 152], fill=col)
    d.rectangle([340, 108, 398, 118], fill=(150, 104, 196))
    d.rectangle([358, 82, 380, 108], fill=col)
    d.rectangle([350, 74, 388, 82], fill=(160, 114, 206))
    d.rectangle([364, 56, 374, 74], fill=(146, 100, 190))
    d.rectangle([360, 114, 366, 130], fill=(250, 220, 140))
    d.rectangle([374, 114, 380, 130], fill=(250, 220, 140))
    d.rectangle([362, 88, 368, 100], fill=(250, 220, 140))
    # end ship
    d.rectangle([200, 96, 246, 106], fill=(88, 60, 128))
    d.polygon([(200, 96), (212, 106), (200, 106)], fill=(60, 40, 92))
    d.rectangle([222, 70, 230, 96], fill=(120, 84, 168))
    d.rectangle([216, 64, 236, 72], fill=(150, 108, 200))
    # chorus plants
    for (cx, base_y) in ((120, 164), (96, 166), (390, 148), (410, 150), (264, 208)):
        d.rectangle([cx - 1, base_y - 34, cx + 1, base_y], fill=(122, 74, 150))
        for _ in range(4):
            bx = cx + rng.randint(-14, 14)
            by = base_y - rng.randint(16, 42)
            d.rectangle([min(cx, bx), by, max(cx, bx), by + 2], fill=(122, 74, 150))
            d.rectangle([bx - 4, by - 6, bx + 4, by + 2], fill=(196, 170, 220))
    return img


def scene_ocean() -> Image.Image:
    rng = random.Random(97)
    img = vgrad(W, H, [(0.0, (40, 140, 190)), (0.25, (28, 104, 160)), (0.55, (18, 70, 128)), (0.82, (10, 44, 96)), (1.0, (6, 24, 64))])
    d = ImageDraw.Draw(img)
    # light rays
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for x0 in range(-40, W, 64):
        ld.polygon([(x0, 0), (x0 + 26, 0), (x0 + 96, H), (x0 + 30, H)], fill=(170, 230, 250, 26))
    layer = layer.filter(ImageFilter.GaussianBlur(4))
    base = img.convert("RGBA")
    base.alpha_composite(layer)
    img.paste(base.convert("RGB"))
    d = ImageDraw.Draw(img)
    # surface shimmer
    for y in range(0, 14, 2):
        for _ in range(10):
            x = rng.randrange(0, W - 30)
            d.rectangle([x, y, x + rng.randrange(10, 40), y + 1], fill=(150, 220, 240))
    # stone ruins silhouette
    for (x, y, w, h) in ((60, 150, 16, 90), (84, 130, 18, 110), (110, 150, 16, 90), (76, 130, 44, 8)):
        d.rectangle([x, y, x + w, y + h], fill=(24, 52, 84))
        d.rectangle([x, y, x + 4, y + h], fill=(44, 80, 110))
    # seabed
    for x in range(W):
        y = 232 + int(8 * math.sin(x / 38.0)) + int(4 * math.sin(x / 15.0))
        d.rectangle([x, y, x, H], fill=(168, 152, 110))
        d.rectangle([x, y + 10, x, H], fill=(128, 112, 82))
    for _ in range(40):
        x = rng.randrange(0, W)
        y = rng.randrange(238, H - 3)
        d.rectangle([x, y, x + rng.randrange(3, 10), y + rng.randrange(2, 5)], fill=rng.choice(((196, 180, 134), (140, 124, 92), (110, 96, 72))))
    # coral blocks
    corals = [(40, (236, 110, 130)), (110, (250, 180, 90)), (210, (170, 110, 236)), (300, (90, 210, 200)), (392, (244, 130, 170)), (448, (250, 200, 100))]
    for (cx, col) in corals:
        for _ in range(5):
            bx = cx + rng.randint(-16, 16)
            by = 244 - rng.randint(0, 30)
            w = rng.randint(8, 16)
            h = rng.randint(8, 22)
            d.rectangle([bx, by, bx + w, by + h], fill=col)
            d.rectangle([bx, by, bx + w, by + 3], fill=tuple(min(255, c + 40) for c in col))
        d.rectangle([cx - 3, 246, cx + 3, 258], fill=tuple(max(0, c - 60) for c in col))
    # kelp
    for (cx, hgt) in ((160, 110), (168, 84), (346, 128), (354, 92), (260, 70)):
        for i in range(hgt // 8):
            d.rectangle([cx + (2 if i % 2 else -2), 256 - i * 8, cx + 4 + (2 if i % 2 else -2), 256 - i * 8 + 6], fill=(30, 130, 96))
    # fish blocks
    for _ in range(14):
        fx = rng.randrange(20, W - 30)
        fy = rng.randrange(60, 190)
        col = rng.choice(((250, 190, 80), (250, 120, 100), (120, 210, 250), (250, 240, 180)))
        d.rectangle([fx, fy, fx + 12, fy + 6], fill=col)
        d.rectangle([fx - 5, fy - 2, fx, fy + 8], fill=col)
        d.rectangle([fx + 9, fy + 1, fx + 10, fy + 2], fill=(20, 30, 50))
    # bubbles
    for _ in range(34):
        x = rng.randrange(0, W)
        y = rng.randrange(20, 230)
        s = rng.choice((2, 3, 4))
        d.rectangle([x, y, x + s, y + s], outline=(190, 236, 250), fill=(110, 190, 226))
    return img


def scene_village() -> Image.Image:
    rng = random.Random(101)
    img = vgrad(W, H, [(0.0, (64, 96, 140)), (0.3, (120, 142, 168)), (0.55, (236, 176, 120)), (0.72, (255, 206, 140)), (1.0, (104, 112, 96))])
    glow(img, (40, 130, 190, 280), (255, 190, 110), 28, 170)
    d = ImageDraw.Draw(img)
    d.rectangle([92, 150, 140, 198], fill=(255, 226, 160))
    for (x, y, w, h) in ((30, 40, 110, 12), (220, 62, 90, 10), (360, 44, 100, 12), (150, 100, 70, 9)):
        block_cloud(d, x, y, w, h, (255, 214, 176), (226, 164, 130))
    # hills
    for x in range(W):
        y = 172 + int(12 * math.sin(x / 58.0 + 0.4))
        d.rectangle([x, y, x, H], fill=(92, 124, 84))
    # village houses
    def house(cx: int, base_y: int, w: int, h: int, roof=(150, 78, 54), wall=(196, 172, 130)) -> None:
        d.rectangle([cx - w // 2, base_y - h, cx + w // 2, base_y], fill=wall)
        d.rectangle([cx - w // 2, base_y - h, cx - w // 2 + 4, base_y], fill=(168, 144, 108))
        for i in range(h // 2):
            ww = w // 2 + 6 - i * 3
            if ww <= 0:
                break
            d.rectangle([cx - ww, base_y - h - i * 2, cx + ww, base_y - h - i * 2 + 2], fill=roof)
        d.rectangle([cx - 5, base_y - 16, cx + 5, base_y], fill=(96, 62, 40))
        d.rectangle([cx - w // 2 + 8, base_y - h + 10, cx - w // 2 + 18, base_y - h + 22], fill=(255, 214, 120))
        d.rectangle([cx + w // 2 - 18, base_y - h + 10, cx + w // 2 - 8, base_y - h + 22], fill=(255, 204, 104))
        d.rectangle([cx - 2, base_y - h - h // 2 - 8, cx + 2, base_y - h - h // 2 + 4], fill=(120, 84, 60))
    house(70, 204, 58, 34)
    house(150, 196, 42, 26, roof=(160, 88, 60))
    house(372, 206, 64, 38, roof=(132, 70, 50))
    house(436, 198, 40, 26, roof=(160, 88, 60))
    # farm plots
    for y in range(206, 236, 6):
        d.rectangle([206, y, 300, y + 3], fill=(112, 78, 50))
        for x in range(210, 298, 12):
            d.rectangle([x, y - 3, x + 3, y], fill=(104, 160, 84))
    # path + well
    d.polygon([(0, 232), (180, 214), (300, 218), (480, 230), (480, 240), (300, 226), (176, 222), (0, 244)], fill=(190, 168, 124))
    d.rectangle([320, 214, 348, 222], fill=(120, 120, 132))
    d.rectangle([326, 204, 330, 214], fill=(96, 72, 52))
    d.rectangle([338, 204, 342, 214], fill=(96, 72, 52))
    d.rectangle([322, 198, 346, 204], fill=(140, 84, 58))
    # street lanterns glow
    for lx in (118, 196, 332, 404):
        d.rectangle([lx, 206, lx + 3, 232], fill=(78, 56, 40))
        d.rectangle([lx - 3, 198, lx + 6, 206], fill=(255, 214, 120))
        glow(img, (lx - 16, 186, lx + 20, 222), (255, 190, 90), 10, 100)
        d = ImageDraw.Draw(img)
        d.rectangle([lx - 3, 198, lx + 6, 206], fill=(255, 226, 150))
    # trees
    for (cx, ground, th, cr) in ((24, 244, 26, 46), (464, 242, 30, 50), (112, 236, 18, 32)):
        block_tree(d, rng, cx, ground, th, cr, (58, 128, 64))
    # chimney smoke
    for k in range(5):
        d.rectangle([72 + k * 3, 150 - k * 8, 78 + k * 3, 155 - k * 8], fill=(226, 220, 214))
    # ground
    d.rectangle([0, 240, W, H], fill=(80, 106, 70))
    d.rectangle([0, 240, W, 243], fill=(122, 156, 88))
    return img


SCENES = {
    "forest": scene_forest,
    "cherry": scene_cherry,
    "night": scene_night,
    "snow": scene_snow,
    "cave": scene_cave,
    "nether": scene_nether,
    "end": scene_end,
    "ocean": scene_ocean,
    "village": scene_village,
}


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    for name, fn in SCENES.items():
        try:
            save(fn(), name)
        except Exception as exc:  # keep generating the remaining scenes
            print("FAILED", name, type(exc).__name__, exc)


if __name__ == "__main__":
    main()
