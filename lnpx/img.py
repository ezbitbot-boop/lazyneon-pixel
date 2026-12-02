"""Small Pillow helpers shared by every subcommand."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def open_rgba(path) -> Image.Image:
    with Image.open(path) as im:
        im.load()
        return im.convert("RGBA")


def flat_data(im: Image.Image):
    """Native-mode samples across the supported Pillow versions."""
    if hasattr(im, "get_flattened_data"):
        return im.get_flattened_data()
    return im.getdata()


def pixels(im: Image.Image) -> list[tuple[int, int, int, int]]:
    """Row-major RGBA tuples (index = y * width + x)."""
    if im.mode != "RGBA":
        im = im.convert("RGBA")
    return list(flat_data(im))


def from_pixels(w: int, h: int, data) -> Image.Image:
    im = Image.new("RGBA", (w, h))
    im.putdata([tuple(p) for p in data])
    return im


def save(im: Image.Image, path, **kw) -> Path:
    p = Path(path)
    if p.parent and not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    im.save(p, **kw)
    return p


def opaque_colors(im: Image.Image) -> dict[tuple[int, int, int], int]:
    """Distinct RGB of fully opaque pixels (alpha == 255) -> pixel count."""
    out: dict[tuple[int, int, int], int] = {}
    for n, c in im.convert("RGBA").getcolors(maxcolors=im.width * im.height) or []:
        if c[3] == 255:
            k = c[:3]
            out[k] = out.get(k, 0) + n
    return out


def visible_colors(im: Image.Image) -> dict[tuple[int, int, int], int]:
    """Distinct RGB of pixels with alpha > 0 -> pixel count."""
    out: dict[tuple[int, int, int], int] = {}
    for n, c in im.convert("RGBA").getcolors(maxcolors=im.width * im.height) or []:
        if c[3] > 0:
            k = c[:3]
            out[k] = out.get(k, 0) + n
    return out


def alpha_stats(im: Image.Image) -> dict:
    hist = im.convert("RGBA").getchannel("A").histogram()
    total = sum(hist)
    return {"transparent": hist[0], "opaque": hist[255], "semi": total - hist[0] - hist[255], "total": total}


def checker(w: int, h: int, s: int = 8, a=(200, 200, 200), b=(235, 235, 235)) -> Image.Image:
    im = Image.new("RGBA", (w, h), a + (255,))
    d = ImageDraw.Draw(im)
    for y in range(0, h, s):
        for x in range((y // s) % 2 * s, w, 2 * s):
            d.rectangle([x, y, x + s - 1, y + s - 1], fill=b + (255,))
    return im


def upscale(im: Image.Image, k: int) -> Image.Image:
    return im if k == 1 else im.resize((im.width * k, im.height * k), Image.NEAREST)


def on_background(im: Image.Image, bg: str | tuple = "checker", cell: int = 8) -> Image.Image:
    """Composite an RGBA image onto a checkerboard or a solid colour (for previews)."""
    im = im.convert("RGBA")
    if bg == "checker":
        base = checker(im.width, im.height, cell)
    elif bg == "none":
        return im
    else:
        from .color import parse_hex
        rgb = parse_hex(bg) if isinstance(bg, str) else tuple(bg)
        base = Image.new("RGBA", im.size, tuple(rgb) + (255,))
    base.alpha_composite(im)
    return base


def font(size: int = 12):
    """Pillow's bundled font at the requested size (Pillow >= 10.1), else the bitmap default."""
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # pragma: no cover - old Pillow
        return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, fnt) -> tuple[int, int]:
    l, t, r, b = draw.textbbox((0, 0), text, font=fnt)
    return r - l, b - t


def label_strip(width: int, lines: list[str], size: int = 12, fg=(20, 20, 20), bg=(250, 250, 250)) -> Image.Image:
    """A white strip with dark, left-aligned text lines (readable at any preview scale)."""
    fnt = font(size)
    tmp = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lh = max(text_size(tmp, "Ag", fnt)[1], size) + 4
    width = max(width, max((text_size(tmp, s, fnt)[0] for s in lines), default=0) + 10)
    strip = Image.new("RGBA", (max(1, width), lh * max(1, len(lines)) + 4), bg + (255,))
    d = ImageDraw.Draw(strip)
    d.fontmode = "1"  # no anti-aliasing: two colours only, so GIF palettes stay exact
    for i, line in enumerate(lines):
        d.text((4, 2 + i * lh), line, fill=fg + (255,), font=fnt)
    return strip


def parse_size(s: str) -> tuple[int, int]:
    s = s.lower().replace("×", "x")
    if "x" in s:
        a, b = s.split("x", 1)
        w, h = int(a), int(b)
    else:
        w = h = int(s)
    if min(w, h) < 1:
        raise ValueError("size must be positive")
    return w, h
