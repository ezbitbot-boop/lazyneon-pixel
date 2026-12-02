"""Photo / fake-pixel-art -> true pixel grid.

Methods per output cell: box (mean), center (block centre pixel), mode (most common colour), median
(per-channel), kcentroid (centroid of the dominant k-means cluster: keeps hard edges, no blended
colours). `detect_grid` finds a (possibly non-integer, offset) pixel grid in an upscaled or
AI-generated "pixel art" image from colour-change energy per column/row so it can be snapped back.
"""
from __future__ import annotations

import cmath
import math
from collections import Counter

from PIL import Image

from .img import flat_data, from_pixels, pixels

METHODS = ("kcentroid", "mode", "median", "box", "center")


def _cell(px, w, x0, x1, y0, y1):
    return [px[y * w + x] for y in range(y0, y1) for x in range(x0, x1)]


def _kcentroid(cell, k=2, iters=6):
    uniq = Counter(cell)
    if len(uniq) == 1:
        return cell[0]
    pts = list(uniq.items())
    # seed: most common colour and the colour farthest from it
    first = max(pts, key=lambda t: t[1])[0]
    cents = [first]
    while len(cents) < min(k, len(pts)):
        cents.append(max(pts, key=lambda t: min(sum((a - b) ** 2 for a, b in zip(t[0], c)) for c in cents))[0])
    cents = [tuple(float(v) for v in c) for c in cents]
    for _ in range(iters):
        acc = [[0.0, 0.0, 0.0, 0.0] for _ in cents]
        for c, n in pts:
            j = min(range(len(cents)), key=lambda i: sum((a - b) ** 2 for a, b in zip(c, cents[i])))
            s = acc[j]
            s[0] += c[0] * n
            s[1] += c[1] * n
            s[2] += c[2] * n
            s[3] += n
        cents = [(s[0] / s[3], s[1] / s[3], s[2] / s[3]) if s[3] else c for s, c in zip(acc, cents)]
    # final assignment sizes
    sizes = [0] * len(cents)
    members: list[list] = [[] for _ in cents]
    for c, n in pts:
        j = min(range(len(cents)), key=lambda i: sum((a - b) ** 2 for a, b in zip(c, cents[i])))
        sizes[j] += n
        members[j].append((c, n))
    j = max(range(len(cents)), key=lambda i: sizes[i])
    cen = cents[j]
    # return the real member colour nearest the centroid (no invented colours)
    return min(members[j], key=lambda t: sum((a - b) ** 2 for a, b in zip(t[0], cen)))[0]


def _reduce_cell(cell, method, threshold):
    vis = [p for p in cell if p[3] >= threshold]
    if len(vis) * 2 < len(cell):
        return (0, 0, 0, 0)
    rgb = [p[:3] for p in vis]
    if method == "box":
        n = len(rgb)
        c = tuple(int(round(sum(p[i] for p in rgb) / n)) for i in range(3))
    elif method == "median":
        c = tuple(sorted(p[i] for p in rgb)[len(rgb) // 2] for i in range(3))
    elif method == "mode":
        cnt = Counter(rgb)
        top = cnt.most_common(1)[0][1]
        cands = [c for c, n in cnt.items() if n == top]
        if len(cands) > 1:
            mean = [sum(p[i] for p in rgb) / len(rgb) for i in range(3)]
            cands.sort(key=lambda c: sum((a - b) ** 2 for a, b in zip(c, mean)))
        c = cands[0]
    elif method == "kcentroid":
        c = _kcentroid(rgb)
    else:
        raise ValueError(method)
    return (*c, 255)


def resample(im: Image.Image, size: tuple[int, int], method: str = "kcentroid", threshold: int = 128,
             xs: list[float] | None = None, ys: list[float] | None = None, inset: float = 0.0) -> Image.Image:
    """Reduce to `size` cells. Cell edges default to an even split; xs/ys give explicit edges (len = n+1)."""
    if method not in METHODS:
        raise ValueError(f"unknown method {method!r} (choose {', '.join(METHODS)})")
    W, H = size
    w, h = im.size
    if method == "center" and xs is None and ys is None and w % W == 0 and h % H == 0 and w // W == h // H:
        from .metrics import nearest_centre
        return nearest_centre(im.convert("RGBA"), w // W)
    xs = xs or [i * w / W for i in range(W + 1)]
    ys = ys or [i * h / H for i in range(H + 1)]
    px = pixels(im)
    out = []
    for j in range(H):
        for i in range(W):
            x0f, x1f, y0f, y1f = xs[i], xs[i + 1], ys[j], ys[j + 1]
            if method == "center":
                cx = min(w - 1, max(0, int((x0f + x1f) / 2)))
                cy = min(h - 1, max(0, int((y0f + y1f) / 2)))
                p = px[cy * w + cx]
                out.append(p if p[3] >= threshold else (0, 0, 0, 0))
                continue
            dx, dy = (x1f - x0f) * inset, (y1f - y0f) * inset
            x0 = max(0, int(math.floor(x0f + dx)))
            x1 = min(w, max(x0 + 1, int(math.ceil(x1f - dx))))
            y0 = max(0, int(math.floor(y0f + dy)))
            y1 = min(h, max(y0 + 1, int(math.ceil(y1f - dy))))
            out.append(_reduce_cell(_cell(px, w, x0, x1, y0, y1), method, threshold))
    return from_pixels(W, H, out)


# ----------------------------------------------------------------------------- grid detection

def _profiles(im: Image.Image) -> tuple[list[float], list[float]]:
    rgba = im.convert("RGBA")
    w, h = rgba.size
    px = list(flat_data(rgba))

    def d(p, q):
        return abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) + abs(p[3] - q[3])

    col = [0.0] * w
    row = [0.0] * h
    for y in range(h):
        base = y * w
        for x in range(1, w):
            col[x] += d(px[base + x], px[base + x - 1])
    for y in range(1, h):
        a, b = y * w, (y - 1) * w
        row[y] = sum(d(px[a + x], px[b + x]) for x in range(w))
    return col, row


def _best_period(profile: list[float], pmin: float, pmax: float) -> tuple[float, float, float]:
    """Measure how much edge energy has a common phase at each candidate frequency."""
    total = sum(profile)
    n = len(profile)
    if not total or sum(v > 0 for v in profile) < 2:
        return 1.0, 0.0, 0.0
    # Analyse at most 512 columns/rows around the densest section. At eight
    # samples per frequency bin the end-to-end phase error is below 1/8 cell.
    if n > 512:
        start = max(range(0, n - 511, 256), key=lambda i: sum(profile[i:i + 512]))
        profile_slice = profile[start:start + 512]
    else:
        start, profile_slice = 0, profile
    total = sum(profile_slice)
    if not total:
        return 1.0, 0.0, 0.0
    def measure(period):
        step = cmath.exp(2j * math.pi / period)
        phase = 1 + 0j
        vector = 0j
        for energy in profile_slice:
            vector += phase * energy
            phase *= step
        offset = (start + cmath.phase(vector) * period / (2 * math.pi)) % period
        # An edge slightly before the first pixel still belongs to cell zero.
        if offset > period - 0.55:
            offset -= period
        return period, offset, abs(vector) / total

    bins = 8 * len(profile_slice)
    spectrum = [measure(bins / i) for i in range(math.ceil(bins / pmax), int(bins / pmin) + 1)]
    integers = [measure(k) for k in range(math.ceil(pmin), int(pmax) + 1)]
    best = max([*spectrum, *integers], key=lambda r: r[2])
    # A divisor can line up just as well. Prefer the fundamental among local peaks.
    peaks = [r for i, r in enumerate(spectrum)
             if r[2] >= best[2] - 0.015 and (i == 0 or r[2] >= spectrum[i-1][2])
             and (i + 1 == len(spectrum) or r[2] >= spectrum[i+1][2])]
    if peaks:
        best = max([best, *peaks], key=lambda r: r[0])
    # Use the whole profile to refine phase and period for large canvases.
    period = best[0]
    profile_slice, start, total = profile, 0, sum(profile)
    step = period * period / bins
    return max((measure(period + step * i / 16) for i in range(-16, 17)
                if pmin <= period + step * i / 16 <= pmax), key=lambda r: r[2])


def detect_grid(im: Image.Image, pmin: float = 2.0, pmax: float | None = None) -> dict:
    """Estimate rectangular cells, keeping native resolution when both axes lack evidence."""
    from .metrics import detect_integer_grid
    col, row = _profiles(im)
    exact = detect_integer_grid(im, tol=0) if any(col) and any(row) else None
    if exact:
        px = py = exact[0]
        phx = phy = 0.0
        sx = sy = 1.0
    else:
        pmax = pmax or max(pmin, min(64.0, min(im.size) / 3))
        px, phx, sx = _best_period(col, pmin, pmax)
        py, phy, sy = _best_period(row, pmin, pmax)
        if max(sx, sy) < 0.32:
            px = py = 1.0
            phx = phy = 0.0
        elif sx < 0.32:
            px, phx = py, 0.0
        elif sy < 0.32:
            py, phy = px, 0.0
    nx = max(1, round((im.width - phx) / px))
    ny = max(1, round((im.height - phy) / py))
    return {"cell": [round(px, 4), round(py, 4)], "offset": [round(phx, 3), round(phy, 3)],
            "native_size": [nx, ny], "confidence": [round(sx, 3), round(sy, 3)],
            "integer": abs(px - round(px)) < 0.06 and abs(py - round(py)) < 0.06 and round(px) == round(py)}


def snap(im: Image.Image, grid: dict | None = None, method: str = "mode", threshold: int = 128) -> tuple[Image.Image, dict]:
    """Rebuild the true-resolution image from a detected (or given) grid; samples each cell's interior."""
    g = grid or detect_grid(im)
    (cx, cy), (ox, oy), (nx, ny) = g["cell"], g["offset"], g["native_size"]
    w, h = im.size
    xs = [min(w, max(0.0, ox + i * cx)) for i in range(nx + 1)]
    ys = [min(h, max(0.0, oy + j * cy)) for j in range(ny + 1)]
    xs[0], ys[0] = 0.0, 0.0
    xs[-1], ys[-1] = float(w), float(h)
    return resample(im, (nx, ny), method, threshold, xs, ys, inset=0.2), g


def downscale(im: Image.Image, size: tuple[int, int] | None = None, factor: float | None = None,
              method: str = "kcentroid", threshold: int = 128) -> Image.Image:
    if size is None:
        if factor is None or not math.isfinite(factor) or factor < 1:
            raise ValueError("factor must be at least one")
        size = (max(1, int(round(im.width / factor))), max(1, int(round(im.height / factor))))
    return resample(im, size, method, threshold)
