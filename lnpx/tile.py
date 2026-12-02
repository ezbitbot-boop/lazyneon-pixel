"""Tile tools: seam check, wrap preview (N x M repeat), half offset for repainting seams."""
from __future__ import annotations

from PIL import Image, ImageChops, ImageDraw

from . import metrics as M
from .img import upscale


def seams(im: Image.Image, axes: str = "xy") -> dict:
    out = {}
    for ax in axes:
        out[ax] = M.seam_metrics(im, ax)
        out[ax]["score"] = round(M.seam_score(out[ax]["seam_de"], out[ax]["interior_p90_de"]), 3)
    out["pass"] = all(out[a]["pass"] for a in axes)
    return out


def wrap_preview(im: Image.Image, nx: int = 3, ny: int = 3, scale: int = 2, grid: bool = False,
                 grid_color=(255, 0, 255, 160)) -> Image.Image:
    """Repeat the tile nx by ny times (default 3x3) so seams and repetition are visible."""
    t = upscale(im.convert("RGBA"), scale)
    out = Image.new("RGBA", (t.width * nx, t.height * ny), (0, 0, 0, 0))
    for j in range(ny):
        for i in range(nx):
            out.paste(t, (i * t.width, j * t.height))
    if grid:
        d = ImageDraw.Draw(out)
        for i in range(1, nx):
            d.line([(i * t.width, 0), (i * t.width, out.height)], fill=grid_color)
        for j in range(1, ny):
            d.line([(0, j * t.height), (out.width, j * t.height)], fill=grid_color)
    return out


def offset(im: Image.Image, dx: int | None = None, dy: int | None = None) -> Image.Image:
    """Roll the tile (default by half) so the wrap seams sit in the middle for repainting."""
    dx = im.width // 2 if dx is None else dx
    dy = im.height // 2 if dy is None else dy
    return ImageChops.offset(im.convert("RGBA"), dx, dy)


def template_masks(count):
    """N,E,S,W are bits 0..3. NE,SE,SW,NW need both adjoining cardinals."""
    if count == 16:
        return list(range(16))
    if count != 47:
        raise ValueError("template must have 16 or 47 masks")
    required = (3, 6, 12, 9)
    return [m for m in range(256)
            if all(not m & (16 << i) or m & pair == pair for i, pair in enumerate(required))]


def check_template(im, frame, count, masks=None):
    from .sheet import split
    cells = split(im, frame, skip_empty=False)
    expected = template_masks(count)
    if masks is None:
        masks = expected[:len(cells)] + [None] * max(0, len(cells) - count)
    if not isinstance(masks, list) or len(masks) != len(cells):
        raise ValueError("mask list needs one entry per cell (null for padding)")
    seen, present, errors = set(), set(), []
    for i, (mask, cell) in enumerate(zip(masks, cells)):
        occupied = cell.getchannel("A").getbbox() is not None
        if mask is None:
            if occupied:
                errors.append(f"cell {i} has art in padding")
            continue
        if type(mask) is not int or mask not in expected:
            errors.append(f"cell {i} has an invalid mask")
            continue
        if mask in seen:
            errors.append(f"cell {i} repeats mask {mask}")
        seen.add(mask)
        if occupied:
            present.add(mask)
    missing = sorted(set(expected) - present)
    return {"pass": not errors and not missing, "template": count, "missing": missing, "errors": errors}
