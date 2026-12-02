"""Synthetic fixtures (drawn in code, CC0). No third-party sprites are used anywhere in the tests."""
from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw

INK = (34, 32, 52)
BODY = (91, 110, 225)
SKIN = (238, 195, 154)
BOOT = (102, 57, 49)
CLEAR = (0, 0, 0, 0)


def character(w: int = 32, h: int = 32, phase: int = 0, dx: int = 0, dy: int = 0) -> Image.Image:
    """A small outlined figure; `phase` swings the legs, dx/dy shift the whole figure."""
    im = Image.new("RGBA", (w, h), CLEAR)
    d = ImageDraw.Draw(im)
    cx = w // 2 + dx
    top = h // 6 + dy
    hr = w // 8
    d.ellipse([cx - hr, top, cx + hr, top + 2 * hr], fill=SKIN + (255,), outline=INK + (255,))
    body_top = top + 2 * hr + 1
    body_bot = h - h // 4 + dy
    d.rectangle([cx - hr, body_top, cx + hr, body_bot], fill=BODY + (255,), outline=INK + (255,))
    swing = [-2, 0, 2, 0][phase % 4]
    foot = h - 2 + dy
    d.line([cx - 2, body_bot, cx - 2 + swing, foot], fill=BOOT + (255,), width=2)
    d.line([cx + 2, body_bot, cx + 2 - swing, foot], fill=BOOT + (255,), width=2)
    return im


def walk_sheet(n: int = 4, w: int = 32, h: int = 32, drift: int = 0) -> Image.Image:
    sheet = Image.new("RGBA", (w * n, h), CLEAR)
    for i in range(n):
        sheet.paste(character(w, h, i, dx=drift * i if drift else 0), (i * w, 0))
    return sheet


def seamless_tile(w: int = 32, h: int = 32, colors=((40, 90, 40), (60, 130, 50), (90, 170, 70), (130, 200, 90))) -> Image.Image:
    """Periodic pattern: wraps perfectly in x and y."""
    im = Image.new("RGBA", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            v = math.sin(2 * math.pi * x / w) + math.cos(4 * math.pi * y / h) + 0.5 * math.sin(2 * math.pi * (x + y) / w)
            k = min(len(colors) - 1, max(0, int((v + 2.5) / 5 * len(colors))))
            px[x, y] = colors[k] + (255,)
    return im


def gradient_tile(w: int = 32, h: int = 32) -> Image.Image:
    """Horizontal ramp: strong seam when wrapped in x, perfect in y."""
    im = Image.new("RGBA", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            v = 40 + int(200 * x / (w - 1))
            px[x, y] = (v, v // 2, 255 - v, 255)
    return im


def photo(w: int = 128, h: int = 128, seed: int = 3) -> Image.Image:
    """Procedural 'photo': sky gradient, sun, hills, smooth shading (thousands of colours)."""
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            t = y / h
            r = int(250 * (1 - t) + 40 * t)
            g = int(150 * (1 - t) + 60 * t)
            b = int(90 * (1 - t) + 140 * t)
            if (x - w * 0.7) ** 2 + (y - h * 0.3) ** 2 < (w * 0.12) ** 2:
                r, g, b = 255, 230, 120
            hill = h * 0.65 + h * 0.08 * math.sin(x / w * 6.0)
            if y > hill:
                k = (y - hill) / (h - hill + 1)
                r, g, b = int(40 + 30 * k), int(120 - 50 * k), int(50 + 10 * k)
            n = rnd.randint(-6, 6)
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)))
    return im


def icon(w: int = 32, h: int = 32) -> Image.Image:
    """Potion-like icon: outlined round flask on transparency."""
    im = Image.new("RGBA", (w, h), CLEAR)
    d = ImageDraw.Draw(im)
    d.ellipse([w * 0.2, h * 0.35, w * 0.8, h * 0.92], fill=(200, 40, 60, 255), outline=INK + (255,))
    d.rectangle([w * 0.42, h * 0.12, w * 0.58, h * 0.38], fill=(180, 220, 230, 255), outline=INK + (255,))
    d.rectangle([w * 0.4, h * 0.06, w * 0.6, h * 0.14], fill=(150, 100, 60, 255))
    d.point([(int(w * 0.35), int(h * 0.55))], fill=(255, 255, 255, 255))
    return im


def fake_pixel_art(native: Image.Image, cell: float, offset: float = 0.0, blur: bool = False) -> Image.Image:
    """Upscale by a possibly non-integer cell size with an offset (what image generators produce)."""
    W = int(round(native.width * cell + offset))
    H = int(round(native.height * cell + offset))
    out = Image.new("RGBA", (W, H))
    src = native.convert("RGBA").load()
    px = out.load()
    for y in range(H):
        for x in range(W):
            sx = min(native.width - 1, max(0, int((x - offset) // cell)))
            sy = min(native.height - 1, max(0, int((y - offset) // cell)))
            px[x, y] = src[sx, sy]
    if blur:
        from PIL import ImageFilter
        out = out.filter(ImageFilter.GaussianBlur(0.6))
    return out


def blocky(w: int = 16, h: int = 16, seed: int = 1, colors: int = 6) -> Image.Image:
    """Random flat-colour blocks (a stand-in for native pixel art with large clusters)."""
    rnd = random.Random(seed)
    pal = [(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(colors)]
    im = Image.new("RGBA", (w, h))
    px = im.load()
    for by in range(0, h, 2):
        for bx in range(0, w, 2):
            c = rnd.choice(pal) + (255,)
            for y in range(by, min(h, by + 2)):
                for x in range(bx, min(w, bx + 2)):
                    px[x, y] = c
    return im
