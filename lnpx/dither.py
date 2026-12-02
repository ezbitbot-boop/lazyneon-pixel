"""Dithering onto a fixed palette: none, ordered Bayer (2/4/8), error diffusion (Floyd-Steinberg and friends)."""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image

from .color import RGB, Matcher, coords
from .img import from_pixels, pixels

# Error-diffusion kernels: (dx, dy, weight) with a common divisor.
KERNELS = {
    "floyd-steinberg": ([(1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)], 16),
    "atkinson": ([(1, 0, 1), (2, 0, 1), (-1, 1, 1), (0, 1, 1), (1, 1, 1), (0, 2, 1)], 8),
    "sierra-lite": ([(1, 0, 2), (-1, 1, 1), (0, 1, 1)], 4),
    "jjn": ([(1, 0, 7), (2, 0, 5), (-2, 1, 3), (-1, 1, 5), (0, 1, 7), (1, 1, 5), (2, 1, 3),
             (-2, 2, 1), (-1, 2, 3), (0, 2, 5), (1, 2, 3), (2, 2, 1)], 48),
}
ALIASES = {"fs": "floyd-steinberg", "floyd": "floyd-steinberg", "bayer": "bayer4", "ordered": "bayer4"}
METHODS = ("none", "checker", "bayer2", "bayer4", "bayer8", *KERNELS)


def bayer(n: int) -> list[list[float]]:
    """Normalised Bayer threshold matrix (values in (0, 1)), n a power of two."""
    m = [[0]]
    while len(m) < n:
        s = len(m)
        m = [[4 * m[y % s][x % s] + [[0, 2], [3, 1]][y // s][x // s] for x in range(2 * s)] for y in range(2 * s)]
    k = n * n
    return [[(v + 0.5) / k for v in row] for row in m]


def palette_spread(palette: list[RGB]) -> float:
    """Mean RGB distance from each palette colour to its nearest neighbour (ordered-dither amplitude)."""
    if len(palette) < 2:
        return 64.0
    ds = [min(math.dist(a, b) for b in palette if b is not a) for a in palette]
    return sum(ds) / len(ds)


def _checker(im, matcher, strength, threshold):
    if not 0 <= strength <= 1:
        raise ValueError("checker strength must be between 0 and 1")
    points = [coords(rgb, matcher.space) for rgb in matcher.palette]

    @lru_cache(maxsize=65536)
    def pair(rgb):
        first = matcher.index(rgb)
        target = coords(rgb, matcher.space)
        best = math.dist(target, points[first]) * strength
        second = first
        if best > 0:
            for index, point in enumerate(points):
                midpoint = tuple((a + b) / 2 for a, b in zip(points[first], point))
                distance = math.dist(target, midpoint)
                if distance < best:
                    second, best = index, distance
        # Fix phase by palette order even when the nearest swatch changes.
        return matcher.palette[min(first, second)], matcher.palette[max(first, second)]

    data = pixels(im)
    for i, pixel in enumerate(data):
        if pixel[3] >= threshold:
            y, x = divmod(i, im.width)
            data[i] = (*pair(pixel[:3])[(x + y) % 2], 255)
        else:
            data[i] = (0, 0, 0, 0)
    return from_pixels(im.width, im.height, data)


def apply(im: Image.Image, palette: list[RGB], method: str = "none", strength: float = 1.0,
          space: str = "oklab", threshold: int = 128, serpentine: bool = True) -> Image.Image:
    method = ALIASES.get(method, method)
    if method not in METHODS:
        raise ValueError(f"unknown dither {method!r} (choose {', '.join(METHODS)})")
    m = Matcher(palette, space)
    if method == "checker":
        return _checker(im, m, strength, threshold)
    w, h = im.size
    src = pixels(im)
    vis = [p[3] >= threshold for p in src]
    out: list[tuple[int, int, int, int]] = [(0, 0, 0, 0)] * (w * h)
    if method == "none":
        for i, p in enumerate(src):
            if vis[i]:
                out[i] = (*m.nearest(p), 255)
        return from_pixels(w, h, out)
    if method.startswith("bayer"):
        mat = bayer(int(method[5:]))
        n = len(mat)
        amp = palette_spread(m.palette) * strength
        for y in range(h):
            row = mat[y % n]
            for x in range(w):
                i = y * w + x
                if not vis[i]:
                    continue
                t = (row[x % n] - 0.5) * amp
                p = src[i]
                out[i] = (*m.palette[m.nearest_float((p[0] + t, p[1] + t, p[2] + t))], 255)
        return from_pixels(w, h, out)
    taps, div = KERNELS[method]
    buf = [[float(p[0]), float(p[1]), float(p[2])] for p in src]
    for y in range(h):
        rev = serpentine and y % 2 == 1
        xs = range(w - 1, -1, -1) if rev else range(w)
        for x in xs:
            i = y * w + x
            if not vis[i]:
                continue
            old = buf[i]
            c = m.palette[m.nearest_float(old)]
            out[i] = (*c, 255)
            er = ((old[0] - c[0]) * strength, (old[1] - c[1]) * strength, (old[2] - c[2]) * strength)
            for dx, dy, wt in taps:
                nx, ny = (x - dx if rev else x + dx), y + dy
                if 0 <= nx < w and ny < h:
                    j = ny * w + nx
                    if vis[j]:
                        b = buf[j]
                        f = wt / div
                        b[0] += er[0] * f
                        b[1] += er[1] * f
                        b[2] += er[2] * f
    return from_pixels(w, h, out)
