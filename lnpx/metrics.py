"""Pure-Python ports of the pixelart-bench scorer metrics (numpy/scipy/skimage free).

Semantics follow work/pixelart-bench/scorer.py: scipy.ndimage.gaussian_filter (mode 'reflect',
truncate 4.0), skimage structural_similarity (gaussian weights, sigma 1.5, truncate 3.5,
population covariance, crop of (win-1)/2), numpy percentile (linear), skimage rgb2lab.
"""
from __future__ import annotations

import math

from .img import flat_data

from PIL import Image, ImageChops

from .color import lab, luma

Grid = list[list[float]]


# ----------------------------------------------------------------------------- generic

def percentile(vals, q: float) -> float:
    s = sorted(vals)
    if not s:
        return 0.0
    pos = (len(s) - 1) * q / 100.0
    lo = math.floor(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def mean(vals) -> float:
    vals = list(vals)
    return sum(vals) / len(vals) if vals else 0.0


def _reflect(i: int, n: int) -> int:
    if n == 1:
        return 0
    period = 2 * n
    i %= period
    return i if i < n else period - i - 1


def gaussian_kernel(sigma: float, truncate: float) -> list[float]:
    r = int(truncate * sigma + 0.5)
    k = [math.exp(-0.5 * (x / sigma) ** 2) for x in range(-r, r + 1)]
    s = sum(k)
    return [v / s for v in k]


def gaussian_filter(g: Grid, sigma: float, truncate: float = 4.0) -> Grid:
    if sigma <= 0:
        return [row[:] for row in g]
    k = gaussian_kernel(sigma, truncate)
    r = len(k) // 2
    h, w = len(g), len(g[0])
    xi = [[_reflect(x + d, w) for d in range(-r, r + 1)] for x in range(w)]
    tmp = [[sum(kv * row[j] for kv, j in zip(k, xi[x])) for x in range(w)] for row in g]
    yi = [[_reflect(y + d, h) for d in range(-r, r + 1)] for y in range(h)]
    return [[sum(kv * tmp[j][x] for kv, j in zip(k, yi[y])) for x in range(w)] for y in range(h)]


def luma_grid(im: Image.Image) -> Grid:
    rgb = im.convert("RGB")
    w = rgb.width
    data = list(flat_data(rgb))
    return [[luma(p) for p in data[y * w:(y + 1) * w]] for y in range(rgb.height)]


# ----------------------------------------------------------------------------- photo

def _photo_pair(native: Image.Image, src: Image.Image, preblur: float = 1.0) -> tuple[Grid, Grid]:
    ref = src.convert("RGB").resize(native.size, Image.BOX)
    return gaussian_filter(luma_grid(native), preblur), gaussian_filter(luma_grid(ref), preblur)


def ssim(a: Grid, b: Grid, sigma: float = 1.5, truncate: float = 3.5, data_range: float = 1.0) -> float:
    c1, c2 = (0.01 * data_range) ** 2, (0.03 * data_range) ** 2
    h, w = len(a), len(a[0])
    ux, uy = gaussian_filter(a, sigma, truncate), gaussian_filter(b, sigma, truncate)
    uxx = gaussian_filter([[v * v for v in r] for r in a], sigma, truncate)
    uyy = gaussian_filter([[v * v for v in r] for r in b], sigma, truncate)
    uxy = gaussian_filter([[p * q for p, q in zip(r1, r2)] for r1, r2 in zip(a, b)], sigma, truncate)
    pad = int(truncate * sigma + 0.5)
    vals = []
    for y in range(h):
        for x in range(w):
            mx, my = ux[y][x], uy[y][x]
            vx, vy = uxx[y][x] - mx * mx, uyy[y][x] - my * my
            vxy = uxy[y][x] - mx * my
            s = ((2 * mx * my + c1) * (2 * vxy + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2))
            if pad <= y < h - pad and pad <= x < w - pad:
                vals.append(s)
            elif h <= 2 * pad or w <= 2 * pad:
                vals.append(s)
    return mean(vals)


def photo_ssim(native: Image.Image, src: Image.Image) -> float:
    a, b = _photo_pair(native, src)
    return ssim(a, b)


def photo_luma_corr(native: Image.Image, src: Image.Image) -> float:
    a, b = _photo_pair(native, src)
    fa = [v for r in a for v in r]
    fb = [v for r in b for v in r]
    ma, mb = mean(fa), mean(fb)
    num = sum((p - ma) * (q - mb) for p, q in zip(fa, fb))
    d = math.sqrt(sum((p - ma) ** 2 for p in fa) * sum((q - mb) ** 2 for q in fb))
    return num / d if d > 0 else 0.0


def photo_color_de(native: Image.Image, src: Image.Image) -> float:
    a = list(flat_data(native.convert("RGB").resize((8, 8), Image.BOX)))
    b = list(flat_data(src.convert("RGB").resize((8, 8), Image.BOX)))
    return mean(math.dist(lab(p), lab(q)) for p, q in zip(a, b))


# ----------------------------------------------------------------------------- grid

def nearest_centre(im: Image.Image, k: int) -> Image.Image:
    """Downsample by integer k taking the centre pixel of each k*k block (benchmark convention)."""
    w, h = im.width // k, im.height // k
    px = im.load()
    out = Image.new(im.mode, (w, h))
    op = out.load()
    c = k // 2
    for y in range(h):
        for x in range(w):
            op[x, y] = px[x * k + c, y * k + c]
    return out


def block_nonuniform(im: Image.Image, k: int) -> float:
    """Fraction of pixels whose RGBA differs from the centre pixel of their k*k block."""
    im = im.convert("RGBA")
    W, H = im.width // k * k, im.height // k * k
    if W == 0 or H == 0:
        return 1.0
    crop = im.crop((0, 0, W, H))
    up = nearest_centre(crop, k).resize((W, H), Image.NEAREST)
    r, g, b, a = ImageChops.difference(crop, up).split()
    m = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(b, a))
    return 1.0 - m.histogram()[0] / (W * H)


def detect_integer_grid(im: Image.Image, max_k: int = 64, tol: float = 0.005) -> tuple[int, float] | None:
    """Largest k (2..max_k) dividing both sides whose k*k blocks are uniform within tol."""
    w, h = im.size
    for k in range(min(w, h, max_k), 1, -1):
        if w % k == 0 and h % k == 0:
            f = block_nonuniform(im, k)
            if f <= tol:
                return k, f
    return None


# ----------------------------------------------------------------------------- seams

def _lab_rows(im: Image.Image):
    rgb = im.convert("RGB")
    w = rgb.width
    data = [lab(p) for p in flat_data(rgb)]
    return [data[y * w:(y + 1) * w] for y in range(rgb.height)]


def seam_metrics(im: Image.Image, axis: str, factor: float = 1.25, floor: float = 3.0) -> dict:
    """Wrap seam (last col -> first col for 'x', last row -> first row for 'y') against interior edges."""
    rows = _lab_rows(im)
    if axis == "y":
        rows = [list(c) for c in zip(*rows)]
    h, w = len(rows), len(rows[0])
    interior = [mean(math.dist(r[x], r[x + 1]) for r in rows) for x in range(w - 1)]
    seam = mean(math.dist(r[-1], r[0]) for r in rows)
    p90 = percentile(interior, 90) if interior else 0.0
    limit = max(factor * p90, floor)
    rgb = im.convert("RGB")
    px = rgb.load()
    if axis == "x":
        match = mean(1.0 if px[w - 1, y] == px[0, y] else 0.0 for y in range(h))
    else:
        match = mean(1.0 if px[x, rgb.height - 1] == px[x, 0] else 0.0 for x in range(rgb.width))
    return {"seam_de": round(seam, 3), "interior_p90_de": round(p90, 3), "limit_de": round(limit, 3),
            "edge_exact_match_frac": round(match, 4), "pass": seam <= limit}


def seam_score(seam: float, p90: float, floor: float = 3.0) -> float:
    """1 when the seam is no stronger than a typical interior edge; 0 at 3x that level (round-2 quality)."""
    base = max(p90, floor)
    return min(1.0, max(0.0, 1 - max(0.0, seam - base) / (2 * base)))


# ----------------------------------------------------------------------------- shapes

def alpha_mask(im: Image.Image) -> list[list[bool]]:
    a = im.convert("RGBA").getchannel("A")
    w = a.width
    d = list(flat_data(a))
    return [[v > 0 for v in d[y * w:(y + 1) * w]] for y in range(a.height)]


def bbox(mask) -> list[int] | None:
    xs = [x for row in mask for x, v in enumerate(row) if v]
    ys = [y for y, row in enumerate(mask) if any(row)]
    if not xs:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def components(mask, connectivity: int = 4) -> list[list[tuple[int, int]]]:
    h = len(mask)
    w = len(mask[0]) if h else 0
    seen = [[False] * w for _ in range(h)]
    nb = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    if connectivity == 8:
        nb += [(1, 1), (1, -1), (-1, 1), (-1, -1)]
    out = []
    for y in range(h):
        for x in range(w):
            if mask[y][x] and not seen[y][x]:
                seen[y][x] = True
                stack, comp = [(x, y)], []
                while stack:
                    cx, cy = stack.pop()
                    comp.append((cx, cy))
                    for dx, dy in nb:
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < w and 0 <= ny < h and mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True
                            stack.append((nx, ny))
                out.append(comp)
    return out


def largest_component_share(mask) -> float:
    comps = components(mask, 4)
    if not comps:
        return 0.0
    sizes = [len(c) for c in comps]
    return max(sizes) / sum(sizes)


def iou(a, b) -> float:
    inter = union = 0
    for ra, rb in zip(a, b):
        for p, q in zip(ra, rb):
            inter += p and q
            union += p or q
    return inter / union if union else 0.0


def border_ring_alpha(im: Image.Image) -> list[int]:
    a = im.convert("RGBA").getchannel("A")
    w, h = a.size
    px = a.load()
    ring = [px[x, 0] for x in range(w)] + [px[x, h - 1] for x in range(w)]
    ring += [px[0, y] for y in range(1, h - 1)] + [px[w - 1, y] for y in range(1, h - 1)]
    return ring
