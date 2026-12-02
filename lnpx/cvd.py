"""Severity-1 Machado, Oliveira & Fernandes (2009), doi:10.1109/TVCG.2009.113."""
import math
from functools import lru_cache
from itertools import combinations

from .color import _LIN, delta_e76, srgb_byte, to_hex
from .img import flat_data, from_pixels

MATRICES = {
    "protan": ((.152286, 1.052583, -.204868), (.114503, .786281, .099216), (-.003882, -.048116, 1.051998)),
    "deutan": ((.367322, .860646, -.227968), (.280085, .672501, .047413), (-.011820, .042940, .968881)),
    "tritan": ((1.255528, -.076749, -.178779), (-.078411, .930809, .147602), (.004733, .691367, .303900)),
}


@lru_cache(maxsize=8192)
def simulate(rgb, mode):
    r, g, b = (_LIN[c] for c in rgb)
    return tuple(srgb_byte(x*r + y*g + z*b) for x, y, z in MATRICES[mode])


def preview(im, mode):
    return from_pixels(*im.size, (simulate(p[:3], mode) + (p[3],) if p[3] else p for p in flat_data(im)))


def report(colors, mode, threshold):
    if type(threshold) not in (int, float) or not math.isfinite(threshold) or threshold < 0:
        raise ValueError("CVD threshold must be finite and nonnegative")
    mapped = {c: simulate(c, mode) for c in sorted(set(colors))}
    collisions = []
    for a, b in combinations(mapped, 2):
        distance = delta_e76(mapped[a], mapped[b])
        if distance < threshold:
            collisions.append({"colors": [to_hex(a), to_hex(b)], "delta_e": round(distance, 5)})
    return {"mode": mode, "metric": "CIE76", "threshold": threshold, "color_count": len(mapped),
            "collisions": collisions, "pass": not collisions}
