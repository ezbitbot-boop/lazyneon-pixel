"""One native pixel of silhouette outline, sampled from the unmodified image."""
from functools import lru_cache

from .color import delta_e76, oklab
from .palettes import ramp


def outline(im, position, diagonal, color, palette=None):
    offsets = [(0, -1), (-1, 0), (1, 0), (0, 1)]
    if diagonal:
        offsets.extend([(-1, -1), (1, -1), (-1, 1), (1, 1)])
    out = im.copy()
    source, dest = im.load(), out.load()
    inner = position == "inner"

    @lru_cache(maxsize=4096)
    def shade(rgb):
        shadow = ramp(rgb, 5, 0)[0]
        if palette is None:
            return shadow
        darker = (p for p in palette if oklab(p)[0] < oklab(rgb)[0])
        return min(darker, key=lambda p: delta_e76(shadow, p), default=rgb)

    for y in range(im.height):
        for x in range(im.width):
            pixel = source[x, y]
            if bool(pixel[3]) != inner:
                continue
            for dx, dy in offsets:
                nx, ny = x + dx, y + dy
                other = source[nx, ny] if 0 <= nx < im.width and 0 <= ny < im.height else (0, 0, 0, 0)
                if bool(other[3]) != inner:
                    fill = pixel if inner else other
                    dest[x, y] = (color or shade(fill[:3])) + (pixel[3] if inner else 255,)
                    break
    return out
