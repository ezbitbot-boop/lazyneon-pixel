"""Colour maths: hex parsing, sRGB -> CIELAB / Oklab, distances, nearest-palette lookup.

CIELAB follows skimage.color.rgb2lab (D65, 2 degree observer) so deltaE76 values match the
benchmark scorer. Oklab follows Björn Ottosson's reference (https://bottosson.github.io/posts/oklab/).
"""
from __future__ import annotations

import math
from functools import lru_cache

RGB = tuple[int, int, int]


def parse_hex(h: str) -> RGB:
    s = h.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) == 8:  # RRGGBBAA: drop alpha
        s = s[:6]
    if len(s) != 6 or any(c not in "0123456789abcdefABCDEF" for c in s):
        raise ValueError(f"not a hex colour: {h!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def to_hex(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb[:3])


def _lin(c: float) -> float:
    return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92


_LIN = [_lin(i / 255.0) for i in range(256)]


@lru_cache(maxsize=1 << 16)
def lab(rgb: RGB) -> tuple[float, float, float]:
    r, g, b = _LIN[rgb[0]], _LIN[rgb[1]], _LIN[rgb[2]]
    x = (0.412453 * r + 0.357580 * g + 0.180423 * b) / 0.95047
    y = 0.212671 * r + 0.715160 * g + 0.072169 * b
    z = (0.019334 * r + 0.119193 * g + 0.950227 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0

    fx, fy, fz = f(x), f(y), f(z)
    return 116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)


@lru_cache(maxsize=1 << 16)
def oklab(rgb: RGB) -> tuple[float, float, float]:
    r, g, b = _LIN[rgb[0]], _LIN[rgb[1]], _LIN[rgb[2]]
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(v) ** (1.0 / 3.0), v) for v in (l_, m_, s_))
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def oklab_to_rgb(L: float, a: float, b: float) -> RGB:
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    r = 4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_
    g = -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_
    bb = -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_

    return srgb_byte(r), srgb_byte(g), srgb_byte(bb)


def srgb_byte(c: float) -> int:
    c = min(1.0, max(0.0, c))
    v = 1.055 * c ** (1 / 2.4) - 0.055 if c > 0.0031308 else 12.92 * c
    return int(round(v * 255))


def oklch(rgb: RGB) -> tuple[float, float, float]:
    L, a, b = oklab(rgb)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360.0


def oklch_to_rgb(L: float, C: float, h: float) -> RGB:
    return oklab_to_rgb(L, C * math.cos(math.radians(h)), C * math.sin(math.radians(h)))


def delta_e76(a: RGB, b: RGB) -> float:
    la, lb = lab(a), lab(b)
    return math.dist(la, lb)


def luma(rgb) -> float:
    """Rec.601 luma in 0..1 (same weights as the benchmark scorer)."""
    return (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255.0


SPACES = ("oklab", "lab", "rgb")


def coords(rgb: RGB, space: str):
    if space == "oklab":
        return oklab(rgb)
    if space == "lab":
        return lab(rgb)
    if space == "rgb":
        return rgb
    raise ValueError(f"unknown colour space {space!r} (choose {', '.join(SPACES)})")


class Matcher:
    """Nearest palette colour with a per-colour cache. Distances in the chosen space."""

    def __init__(self, palette: list[RGB], space: str = "oklab"):
        if not palette:
            raise ValueError("empty palette")
        self.palette = [tuple(c[:3]) for c in palette]
        self.space = space
        self._pc = [coords(c, space) for c in self.palette]
        self._cache: dict[RGB, int] = {}

    def index(self, rgb) -> int:
        key = (rgb[0], rgb[1], rgb[2])
        i = self._cache.get(key)
        if i is None:
            p = coords(key, self.space)
            best, bd = 0, float("inf")
            for j, q in enumerate(self._pc):
                d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
                if d < bd:
                    best, bd = j, d
            self._cache[key] = i = best
        return i

    def nearest(self, rgb) -> RGB:
        return self.palette[self.index(rgb)]

    def nearest_float(self, rgb_f) -> int:
        """Index of the nearest palette colour for an unclamped float RGB (used by error diffusion)."""
        return self.index(tuple(min(255, max(0, int(round(v)))) for v in rgb_f[:3]))


def contrast(a: RGB, b: RGB) -> float:
    """Contrast ratio for two opaque sRGB colours, using linear relative luminance."""
    def luminance(rgb):
        r, g, b = (_LIN[channel] for channel in rgb)
        return .2126 * r + .7152 * g + .0722 * b

    low, high = sorted((luminance(a), luminance(b)))
    return (high + .05) / (low + .05)
