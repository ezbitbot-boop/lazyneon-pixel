"""Colour reduction: median cut, k-means (Oklab), Pillow octree; palette remapping with dithering."""
from __future__ import annotations

import math

from PIL import Image

from .color import RGB, Matcher, oklab, oklab_to_rgb
from .img import from_pixels, pixels

METHODS = ("kmeans", "mediancut", "octree")


def binarize_alpha(im: Image.Image, threshold: int = 128) -> Image.Image:
    """Alpha >= threshold -> 255, else fully transparent (RGB zeroed). Pixel art has no semi-transparency."""
    px = pixels(im)
    out = [(p[0], p[1], p[2], 255) if p[3] >= threshold else (0, 0, 0, 0) for p in px]
    return from_pixels(im.width, im.height, out)


def weighted_colors(im: Image.Image, threshold: int = 128) -> list[tuple[RGB, int]]:
    hist: dict[RGB, int] = {}
    for n, c in im.convert("RGBA").getcolors(maxcolors=im.width * im.height) or []:
        if c[3] >= threshold:
            hist[c[:3]] = hist.get(c[:3], 0) + n
    return sorted(hist.items())


def median_cut(colors: list[tuple[RGB, int]], n: int) -> list[RGB]:
    """Weighted median cut in RGB: split the box with the largest (range x pixel count) at its weighted median."""
    if not colors:
        return []
    if len(colors) <= n:
        return [c for c, _ in colors]
    boxes = [list(colors)]

    def score(box):
        if len(box) < 2:
            return -1
        rng = max(max(c[0][i] for c in box) - min(c[0][i] for c in box) for i in range(3))
        return rng * math.sqrt(sum(w for _, w in box))

    while len(boxes) < n:
        i = max(range(len(boxes)), key=lambda j: score(boxes[j]))
        box = boxes[i]
        if score(box) <= 0:
            break
        ch = max(range(3), key=lambda k: max(c[0][k] for c in box) - min(c[0][k] for c in box))
        box.sort(key=lambda c: c[0][ch])
        total = sum(w for _, w in box)
        acc, cut = 0, 1
        for j, (_, w) in enumerate(box):
            acc += w
            if acc >= total / 2:
                cut = min(max(j + 1, 1), len(box) - 1)
                break
        boxes[i:i + 1] = [box[:cut], box[cut:]]
    out = []
    for box in boxes:
        tw = sum(w for _, w in box)
        out.append(tuple(int(round(sum(c[k] * w for c, w in box) / tw)) for k in range(3)))
    return _unique(out)


def kmeans(colors: list[tuple[RGB, int]], n: int, iters: int = 12, init: list[RGB] | None = None) -> list[RGB]:
    """Weighted k-means in Oklab over distinct colours, seeded by median cut."""
    if len(colors) <= n:
        return [c for c, _ in colors]
    pts = [(oklab(c), w) for c, w in colors]
    cents = [oklab(c) for c in (init or median_cut(colors, n))]
    for _ in range(iters):
        sums = [[0.0, 0.0, 0.0, 0.0] for _ in cents]
        moved = 0.0
        for p, w in pts:
            best, bd = 0, float("inf")
            for j, q in enumerate(cents):
                d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
                if d < bd:
                    best, bd = j, d
            s = sums[best]
            s[0] += p[0] * w
            s[1] += p[1] * w
            s[2] += p[2] * w
            s[3] += w
        new = []
        for s, q in zip(sums, cents):
            if s[3] == 0:
                new.append(q)
                continue
            c = (s[0] / s[3], s[1] / s[3], s[2] / s[3])
            moved = max(moved, math.dist(c, q))
            new.append(c)
        cents = new
        if moved < 1e-4:
            break
    return _unique(oklab_to_rgb(*c) for c in cents)


def octree(im: Image.Image, n: int, threshold: int = 128) -> list[RGB]:
    visible = [p[:3] for p in pixels(im) if p[3] >= threshold]
    if not visible:
        return []
    rgb = Image.new("RGB", (len(visible), 1))
    rgb.putdata(visible)
    q = rgb.quantize(colors=n, method=Image.Quantize.FASTOCTREE)
    pal = q.getpalette()[: 3 * n]
    used = {i for _, i in q.getcolors(maxcolors=1 << 16)}
    return _unique(tuple(pal[3 * i:3 * i + 3]) for i in sorted(used))


def _unique(cols) -> list[RGB]:
    seen, out = set(), []
    for c in cols:
        c = tuple(int(v) for v in c)
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def build_palette(im: Image.Image, n: int, method: str = "kmeans", threshold: int = 128) -> list[RGB]:
    if not 1 <= n <= 256:
        raise ValueError("colors must be between 1 and 256")
    cols = weighted_colors(im, threshold)
    if method == "mediancut":
        return median_cut(cols, n)
    if method == "kmeans":
        return kmeans(cols, n)
    if method == "octree":
        # FASTOCTREE can combine nearby shades even when no reduction is needed.
        if len(cols) <= n:
            return [c for c, _ in cols]
        return octree(im, n, threshold)
    raise ValueError(f"unknown method {method!r} (choose {', '.join(METHODS)})")


def remap(im: Image.Image, palette: list[RGB], space: str = "oklab", threshold: int = 128) -> Image.Image:
    """Map every visible pixel to its nearest palette colour (no dithering)."""
    m = Matcher(palette, space)
    out = [(*m.nearest(p), 255) if p[3] >= threshold else (0, 0, 0, 0) for p in pixels(im)]
    return from_pixels(im.width, im.height, out)


def reduce(im: Image.Image, colors: int | None = None, palette: list[RGB] | None = None, method: str = "kmeans",
           dither: str = "none", strength: float = 1.0, space: str = "oklab", threshold: int = 128) -> tuple[Image.Image, list[RGB]]:
    """Quantize to `colors` colours (built from the image) or onto a fixed `palette`."""
    if palette is None:
        if not colors:
            raise ValueError("give colors=N or a palette")
        palette = build_palette(im, colors, method, threshold)
        if not palette:
            return Image.new("RGBA", im.size), []
    from .dither import apply as dither_apply
    out = dither_apply(im, palette, dither, strength=strength, space=space, threshold=threshold)
    return out, palette
