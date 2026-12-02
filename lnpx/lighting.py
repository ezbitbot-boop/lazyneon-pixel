"""Sobel height normals and diffuse lighting on the native pixel grid."""
import math

from PIL import Image, ImageChops

from .color import Matcher, _LIN, srgb_byte
from .img import flat_data, visible_colors


def _encoded_normal(nx, ny, smooth):
    if smooth:
        length = math.hypot(nx, ny, 1)
        normal = (nx / length, ny / length, 1 / length)
    else:
        azimuth = round(math.atan2(ny, nx) / (math.pi / 4)) * (math.pi / 4)
        tilt = round(math.atan(math.hypot(nx, ny)) / (math.pi / 8)) * (math.pi / 8)
        normal = (math.sin(tilt) * math.cos(azimuth), math.sin(tilt) * math.sin(azimuth), math.cos(tilt))
    return tuple(round(128 + 127 * v) for v in normal)


def normalmap(im, height, use_mask, strength, smooth):
    if strength < 0:
        raise ValueError("strength must be nonnegative")
    if height.size != im.size:
        raise ValueError("height source and sprite must have the same dimensions")
    alpha = height.getchannel("A")
    if use_mask and alpha.getextrema()[0] < 255:
        heights = alpha
    else:
        heights = ImageChops.multiply(height.convert("L"), alpha)

    samples = heights.load()
    out = Image.new("RGBA", im.size)
    dest, source = out.load(), im.load()
    for y in range(im.height):
        top, bottom = max(0, y - 1), min(im.height - 1, y + 1)
        for x in range(im.width):
            opacity = source[x, y][3]
            if opacity == 0:
                dest[x, y] = (128, 128, 255, 0)
                continue
            left, right = max(0, x - 1), min(im.width - 1, x + 1)
            dx = ((samples[right, top] - samples[left, top]) + 2 * (samples[right, y] - samples[left, y])
                  + (samples[right, bottom] - samples[left, bottom]))
            dy = ((samples[left, bottom] - samples[left, top]) + 2 * (samples[x, bottom] - samples[x, top])
                  + (samples[right, bottom] - samples[right, top]))
            scale = strength / (8 * 255)
            dest[x, y] = _encoded_normal(-dx * scale, dy * scale, smooth) + (opacity,)
    return out


def light(im, normals, direction, palette):
    if normals.size != im.size:
        raise ValueError("normal map and sprite must have the same dimensions")
    largest = max(map(abs, direction))
    if largest == 0:
        raise ValueError("light direction must be nonzero")
    scaled = [v / largest for v in direction]
    length = math.hypot(*scaled)
    direction = [v / length for v in scaled]
    matcher = Matcher(palette or [*visible_colors(im), (0, 0, 0)])
    out = im.copy()
    shaded = []
    for p, n in zip(flat_data(im), flat_data(normals)):
        if not p[3]:
            shaded.append(p)
            continue
        # A missing normal at a visible texel represents a flat surface.
        normal = [max(-127, c - 128) for c in n[:3]] if n[3] else (0, 0, 127)
        length = math.hypot(*normal)
        if not length:
            raise ValueError("zero-length normal at a visible pixel")
        diffuse = max(0, sum(v * d for v, d in zip(normal, direction)) / length)
        rgb = tuple(srgb_byte(_LIN[c] * diffuse) for c in p[:3])
        shaded.append(matcher.nearest(rgb) + (p[3],))
    out.putdata(shaded)
    return out
