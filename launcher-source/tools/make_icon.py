# -*- coding: utf-8 -*-
"""Builds the Veloce pixel shield icon (PNG, ICO, favicon SVG).

Usage: py tools/make_icon.py
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

GRID = [
    "................",
    "..############..",
    ".#GGGGGGGGGGGG#.",
    ".#GWWGGGGGGWWG#.",
    ".#GWwGGGGGGwWG#.",
    ".#GWwGGGGGGwWG#.",
    ".#GGWwGGGGwWGG#.",
    ".#GGWwGGGGwWGG#.",
    ".#GGGWwGGwWGGG#.",
    ".#GGGWwGGwWGGG#.",
    ".#GGGGWwwWGGGG#.",
    ".#GGGGGWwGGGGG#.",
    ".#GGGGGGwGGGGG#.",
    "..#GGGGwGGGG#...",
    "...#GGGGGGG#....",
    "....#######.....",
]

PALETTE = {
    "#": (10, 26, 16, 255),
    "G": (62, 154, 58, 255),
    "g": (47, 122, 46, 255),
    "W": (244, 255, 238, 255),
    "w": (176, 224, 168, 255),
}


def make_rgba() -> Image.Image:
    size = len(GRID)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = img.load()
    for y, row in enumerate(GRID):
        for x, ch in enumerate(row):
            if ch in PALETTE:
                px[x, y] = PALETTE[ch]
    # subtle shading on the right/bottom half of the shield body
    for y in range(size):
        for x in range(size):
            r, g, b, a = px[x, y]
            if (r, g, b) == PALETTE["G"] and (x + y) > 20:
                px[x, y] = (52, 136, 50, 255)
    return img


def make_svg() -> str:
    rects = []
    for y, row in enumerate(GRID):
        for x, ch in enumerate(row):
            if ch not in PALETTE:
                continue
            r, g, b, _ = PALETTE[ch]
            if ch == "G" and (x + y) > 20:
                r, g, b = (52, 136, 50)
            rects.append(f'<rect x="{x}" y="{y}" width="1" height="1" fill="#{r:02x}{g:02x}{b:02x}"/>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" shape-rendering="crispEdges">'
        + "".join(rects)
        + "</svg>"
    )


def main() -> None:
    icon = make_rgba()
    icon.resize((256, 256), Image.NEAREST).save(ASSETS / "icon.png")
    icon.resize((64, 64), Image.NEAREST).save(ASSETS / "icon_64.png")
    icon.resize((256, 256), Image.NEAREST).save(
        ASSETS / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    )
    (ASSETS / "favicon.svg").write_text(make_svg(), encoding="utf-8")
    print("icon assets written")


if __name__ == "__main__":
    main()
