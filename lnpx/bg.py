"""Background / alpha helpers: remove a flat background, binarize alpha, fill transparency."""
from __future__ import annotations

import math
from collections import Counter

from PIL import Image

from .color import lab, parse_hex
from .img import from_pixels, pixels

CLEAR = (0, 0, 0, 0)


def border_color(im: Image.Image):
    w, h = im.size
    px = pixels(im)
    if w == 1 or h == 1:
        ring = px
    else:
        ring = px[:w] + px[-w:]
        ring += [px[y * w] for y in range(1, h - 1)] + [px[y * w + w - 1] for y in range(1, h - 1)]
    return Counter(p[:3] for p in ring if p[3] > 0).most_common(1)[0][0] if any(p[3] > 0 for p in ring) else None


def remove(im: Image.Image, color: str | None = None, tolerance: float = 10.0, contiguous: bool = True) -> tuple[Image.Image, dict]:
    """Make the background transparent. Default colour = most common border colour; `contiguous`
    flood-fills from the border only (keeps same-coloured pixels inside the subject)."""
    im = im.convert("RGBA")
    w, h = im.size
    px = pixels(im)
    key = parse_hex(color) if color else border_color(im)
    if key is None:
        return im, {"removed": 0, "color": None}
    kl = lab(key)

    def match(p):
        return p[3] > 0 and math.dist(lab(p[:3]), kl) <= tolerance

    hit = [False] * (w * h)
    if contiguous:
        stack = [i for i in list(range(w)) + [(h - 1) * w + x for x in range(w)] + [y * w for y in range(h)] + [y * w + w - 1 for y in range(h)]]
        stack = [i for i in stack if match(px[i])]
        for i in stack:
            hit[i] = True
        while stack:
            i = stack.pop()
            x, y = i % w, i // w
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < w and 0 <= ny < h:
                    j = ny * w + nx
                    if not hit[j] and match(px[j]):
                        hit[j] = True
                        stack.append(j)
    else:
        hit = [match(p) for p in px]
    out = [CLEAR if hit[i] else p for i, p in enumerate(px)]
    return from_pixels(w, h, out), {"removed": sum(hit), "color": "#%02x%02x%02x" % key}


def binarize(im: Image.Image, threshold: int = 128) -> Image.Image:
    return from_pixels(im.width, im.height, [(p[0], p[1], p[2], 255) if p[3] >= threshold else CLEAR for p in pixels(im)])


def fill(im: Image.Image, color: str = "#000000", threshold: int = 128) -> Image.Image:
    base = Image.new("RGBA", im.size, parse_hex(color) + (255,))
    base.alpha_composite(binarize(im, threshold))
    return base
