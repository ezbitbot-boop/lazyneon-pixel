"""Pixel-art scalers: nearest (integer), Scale2x/EPX, Scale3x (AdvMAME3x), Scale4x; RotSprite-style rotation.

Scale2x/Scale3x rules follow Andrea Mazzoleni's public algorithm description
(https://www.scale2x.it/algorithm). RotSprite follows Xenowhirl's method as described on
Wikipedia ("Pixel-art scaling algorithms"): upscale 8x with Scale2x three times, rotate with
nearest sampling, read back at native resolution. No code was copied from either project.
"""
from __future__ import annotations

import math

from PIL import Image

from .img import from_pixels, pixels

METHODS = ("nearest", "scale2x", "scale3x", "scale4x")


def nearest(im: Image.Image, k: int) -> Image.Image:
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


def scale2x(im: Image.Image) -> Image.Image:
    w, h = im.size
    p = pixels(im)
    W = 2 * w
    out = [None] * (4 * w * h)
    for y in range(h):
        ym, yp = max(0, y - 1), min(h - 1, y + 1)
        for x in range(w):
            xm, xp = max(0, x - 1), min(w - 1, x + 1)
            E = p[y * w + x]
            A, D = p[ym * w + x], p[yp * w + x]  # up, down
            C, B = p[y * w + xm], p[y * w + xp]  # left, right
            e0 = A if (C == A and C != D and A != B) else E
            e1 = B if (A == B and A != C and B != D) else E
            e2 = C if (D == C and D != B and C != A) else E
            e3 = D if (B == D and B != A and D != C) else E
            i = 2 * y * W + 2 * x
            out[i], out[i + 1], out[i + W], out[i + W + 1] = e0, e1, e2, e3
    return from_pixels(W, 2 * h, out)


def scale3x(im: Image.Image) -> Image.Image:
    w, h = im.size
    p = pixels(im)
    W = 3 * w
    out = [None] * (9 * w * h)
    for y in range(h):
        ym, yp = max(0, y - 1), min(h - 1, y + 1)
        for x in range(w):
            xm, xp = max(0, x - 1), min(w - 1, x + 1)
            A, B, C = p[ym * w + xm], p[ym * w + x], p[ym * w + xp]
            D, E, F = p[y * w + xm], p[y * w + x], p[y * w + xp]
            G, H, I = p[yp * w + xm], p[yp * w + x], p[yp * w + xp]
            if B != H and D != F:
                e0 = D if D == B else E
                e1 = B if (D == B and E != C) or (B == F and E != A) else E
                e2 = F if B == F else E
                e3 = D if (D == B and E != G) or (D == H and E != A) else E
                e5 = F if (B == F and E != I) or (H == F and E != C) else E
                e6 = D if D == H else E
                e7 = H if (D == H and E != I) or (H == F and E != G) else E
                e8 = F if H == F else E
            else:
                e0 = e1 = e2 = e3 = e5 = e6 = e7 = e8 = E
            i = 3 * y * W + 3 * x
            out[i:i + 3] = [e0, e1, e2]
            out[i + W:i + W + 3] = [e3, E, e5]
            out[i + 2 * W:i + 2 * W + 3] = [e6, e7, e8]
    return from_pixels(W, 3 * h, out)


def upscale(im: Image.Image, method: str = "nearest", k: int = 2) -> Image.Image:
    im = im.convert("RGBA")
    if method == "nearest":
        return nearest(im, k)
    if method in ("scale2x", "epx"):
        out = im
        while k >= 2 and k % 2 == 0:
            out, k = scale2x(out), k // 2
        return nearest(out, k) if k > 1 else out
    if method == "scale3x":
        return scale3x(im)
    if method == "scale4x":
        return scale2x(scale2x(im))
    raise ValueError(f"unknown method {method!r} (choose {', '.join(METHODS)})")


def rotate(im: Image.Image, angle: float, method: str = "rotsprite", expand: bool = True) -> Image.Image:
    """Rotate counter-clockwise by `angle` degrees without inventing colours."""
    im = im.convert("RGBA")
    a = angle % 360
    if a in (0, 90, 180, 270) and (expand or im.width == im.height or a in (0, 180)):
        return im if a == 0 else im.transpose({90: Image.ROTATE_90, 180: Image.ROTATE_180, 270: Image.ROTATE_270}[a])
    w, h = im.size
    t = math.radians(angle)
    cos, sin = math.cos(t), math.sin(t)
    if expand:
        W = int(math.ceil(abs(w * cos) + abs(h * sin)))
        H = int(math.ceil(abs(w * sin) + abs(h * cos)))
    else:
        W, H = w, h
    if method == "rotsprite":
        big, k = scale2x(scale2x(scale2x(im))), 8
    elif method == "nearest":
        big, k = im, 1
    else:
        raise ValueError("method must be rotsprite or nearest")
    bp = pixels(big)
    bw, bh = big.size
    cx, cy = w / 2, h / 2
    ox, oy = W / 2, H / 2
    out = []
    for v in range(H):
        for u in range(W):
            dx, dy = u + 0.5 - ox, v + 0.5 - oy
            # inverse of a counter-clockwise rotation in image coordinates (y down)
            sx = cos * dx - sin * dy + cx
            sy = sin * dx + cos * dy + cy
            bx, by = int(math.floor(sx * k)), int(math.floor(sy * k))
            out.append(bp[by * bw + bx] if 0 <= bx < bw and 0 <= by < bh else (0, 0, 0, 0))
    return from_pixels(W, H, out)
