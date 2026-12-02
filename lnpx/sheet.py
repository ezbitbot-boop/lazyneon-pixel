"""Sprite-sheet tools: split, join, align (fix drift), onion skin, GIF/APNG previews, contact sheets."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw
from PIL.PngImagePlugin import Blend, Disposal

from .img import label_strip, on_background, open_rgba, opaque_colors, upscale


def frame_grid(size, frame, cols, rows, margin, spacing):
    if min(margin, spacing) < 0:
        raise ValueError("margin and spacing must be nonnegative")
    width, height = (v - 2 * margin + spacing for v in size)
    if frame is None:
        if not cols:
            raise ValueError("give --frame WxH or --cols N")
        rows = rows or 1
        frame = (width // cols - spacing, height // rows - spacing)
    fw, fh = frame
    if min(fw, fh) < 1:
        raise ValueError("empty frame dimensions")
    cols = cols or width // (fw + spacing)
    rows = rows or height // (fh + spacing)
    if (cols < 1 or rows < 1 or width != cols * (fw + spacing) or height != rows * (fh + spacing)):
        raise ValueError("sheet dimensions do not fit whole frame cells with this margin and spacing")
    return fw, fh, cols, rows


def split(im: Image.Image, frame: tuple[int, int] | None = None, cols: int | None = None, rows: int | None = None,
          margin: int = 0, spacing: int = 0, skip_empty: bool = True) -> list[Image.Image]:
    im = im.convert("RGBA")
    fw, fh, cols, rows = frame_grid(im.size, frame, cols, rows, margin, spacing)
    out = []
    for r in range(rows):
        for c in range(cols):
            x = margin + c * (fw + spacing)
            y = margin + r * (fh + spacing)
            f = im.crop((x, y, x + fw, y + fh))
            if skip_empty and f.getchannel("A").getextrema()[1] == 0:
                continue
            out.append(f)
    return out


def join(frames: list[Image.Image], cols: int | None = None, spacing: int = 0, margin: int = 0) -> Image.Image:
    """Lay frames out left-to-right, top-to-bottom. Smaller frames are bottom-centred in the largest cell."""
    if not frames:
        raise ValueError("no frames")
    if min(spacing, margin) < 0:
        raise ValueError("spacing and margin must be nonnegative")
    fw = max(f.width for f in frames)
    fh = max(f.height for f in frames)
    cols = cols or len(frames)
    rows = math.ceil(len(frames) / cols)
    W = 2 * margin + cols * fw + (cols - 1) * spacing
    H = 2 * margin + rows * fh + (rows - 1) * spacing
    sheet = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        x = margin + (i % cols) * (fw + spacing) + (fw - f.width) // 2
        y = margin + (i // cols) * (fh + spacing) + (fh - f.height)
        sheet.paste(f.convert("RGBA"), (x, y))
    return sheet


def frames_of(im: Image.Image, frame: tuple[int, int] | None, n: int | None = None) -> list[Image.Image]:
    if frame is None:
        if n and n > 1:
            frame = (im.width // n, im.height)
        else:
            return [im.convert("RGBA")]
    fr = split(im, frame, skip_empty=False)
    if n and n > len(fr):
        raise ValueError("requested more frames than the sheet contains")
    return fr[:n] if n else fr


def align(frames: list[Image.Image], anchor: str = "bottom", ref: int = 0) -> tuple[list[Image.Image], list[tuple[int, int]]]:
    """Shift each frame so its opaque bbox matches frame `ref`: 'bottom' = feet line + horizontal centre,
    'center' = bbox centre, 'bottom-only' = feet line only. Returns frames and the (dx, dy) applied."""
    boxes = [f.getchannel("A").getbbox() for f in frames]
    if not 0 <= ref < len(frames):
        raise ValueError("reference frame index out of range")
    rb = boxes[ref]
    if rb is None:
        return frames, [(0, 0)] * len(frames)
    out, shifts = [], []
    for f, b in zip(frames, boxes):
        if b is None:
            out.append(f)
            shifts.append((0, 0))
            continue
        dx = round(((rb[0] + rb[2]) - (b[0] + b[2])) / 2) if anchor in ("bottom", "center") else 0
        if anchor == "center":
            dy = round(((rb[1] + rb[3]) - (b[1] + b[3])) / 2)
        else:
            dy = rb[3] - b[3]
        g = Image.new("RGBA", f.size, (0, 0, 0, 0))
        g.paste(f, (dx, dy))
        out.append(g)
        shifts.append((dx, dy))
    return out, shifts


def onion(frames: list[Image.Image], i: int, opacity: float = 0.35, tint_prev=(255, 60, 60), tint_next=(60, 120, 255)) -> Image.Image:
    """Frame i over tinted silhouettes of the previous (red) and next (blue) frames."""
    n = len(frames)
    base = Image.new("RGBA", frames[i].size, (0, 0, 0, 0))
    for j, tint in ((i - 1, tint_prev), (i + 1, tint_next)):
        if n < 2:
            break
        f = frames[j % n]
        a = f.getchannel("A").point(lambda v: int(v * opacity))
        layer = Image.new("RGBA", f.size, tint + (0,))
        layer.putalpha(a)
        base.alpha_composite(layer)
    base.alpha_composite(frames[i])
    return base


def _labelled(f: Image.Image, scale: int, bg, label: str | None, label_size: int, width: int = 0) -> Image.Image:
    big = on_background(upscale(f, scale), bg, cell=max(4, scale * 2))
    if label is None:
        return big
    strip = label_strip(max(width, big.width), [label], size=label_size)
    out = Image.new("RGBA", (strip.width, big.height + strip.height), (250, 250, 250, 255))
    out.paste(big, ((strip.width - big.width) // 2, 0))
    out.paste(strip, (0, big.height))
    return out


def preview(frames: list[Image.Image], out_path, scale: int = 4, fps: float = 8.0, durations: list[int] | None = None,
            bg="checker", labels: bool = True, name: str = "", label_size: int | None = None) -> Path:
    """Animated preview (.gif, .png = APNG, .webp) at an integer scale with a readable frame label."""
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    n = len(frames)
    if fps <= 0 or not math.isfinite(fps):
        raise ValueError("fps must be positive and finite")
    if len({f.size for f in frames}) != 1:
        raise ValueError("animation frames must have equal dimensions")
    ls = label_size or 18
    labels_text = [f"{name} {i + 1}/{n}".strip() for i in range(n)] if labels else [None] * n
    # Use one shared canvas width so varying digit widths never move the artwork.
    width = max(label_strip(1, [label], size=ls).width for label in labels_text) if labels else 0
    imgs = [_labelled(f, scale, bg, label, ls, width) for f, label in zip(frames, labels_text)]
    dur = durations or [max(1, round(1000 / fps))] * n
    ext = p.suffix.lower()
    if ext == ".gif":
        if bg == "none":
            pal = [im.convert("RGBA") for im in imgs]
            pal[0].save(p, save_all=True, append_images=pal[1:], duration=dur, loop=0, disposal=2, optimize=False)
        else:
            rgb = [im.convert("RGB") for im in imgs]
            rgb[0].save(p, save_all=True, append_images=rgb[1:], duration=dur, loop=0, disposal=2, optimize=False)
    elif ext in (".png", ".apng"):
        imgs[0].save(p, format="PNG", save_all=True, append_images=imgs[1:], duration=dur, loop=0,
                     disposal=Disposal.OP_NONE, blend=Blend.OP_SOURCE)
    elif ext == ".webp":
        imgs[0].save(p, save_all=True, append_images=imgs[1:], duration=dur, loop=0, lossless=True)
    else:
        raise ValueError("preview output must be .gif, .png (APNG) or .webp")
    return p


def strip_preview(frames: list[Image.Image], scale: int = 4, bg="checker", label: bool = True, onion_skin: bool = False) -> Image.Image:
    """Static filmstrip: every frame side by side, scaled, numbered (optionally with onion skin)."""
    shown = [onion(frames, i) if onion_skin else f for i, f in enumerate(frames)]
    n = len(shown)
    tiles = [_labelled(f, scale, bg, f"{i + 1}/{n}" if label else None, max(11, min(20, f.width * scale // 8)))
             for i, f in enumerate(shown)]
    gap = 4
    W = sum(t.width for t in tiles) + gap * (n + 1)
    H = max(t.height for t in tiles) + 2 * gap
    out = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    x = gap
    for t in tiles:
        out.paste(t, (x, gap))
        x += t.width + gap
    return out


def contact(paths: list, out_path, cell: int = 192, cols: int = 4, bg="checker", info: dict | None = None,
            label_size: int = 18, frames=None, onion_skin: bool = False) -> Path:
    """Grid of images, each nearest-scaled by the largest integer that fits `cell`, with name, size,
    colour count and an optional status line (info[path] -> str)."""
    if onion_skin:
        if not frames or len({f.size for f in frames}) != 1:
            raise ValueError("onion contact frames must have equal dimensions")
        if bg == "none":
            bg = "#fff"  # Flatten translucent ghosts onto the white contact sheet.
    items = []
    for i, pth in enumerate(paths):
        im = frames[i] if frames is not None else open_rgba(pth)
        view = onion(frames, i) if onion_skin else im
        k = max(1, min(cell // max(1, im.width), cell // max(1, im.height)))
        if im.width > cell or im.height > cell:
            s = min(cell / im.width, cell / im.height)
            shown, k_txt = view.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.NEAREST), f"/{1 / s:.1f}"
        else:
            shown, k_txt = upscale(view, k), f"x{k}"
        big = on_background(shown, bg, cell=max(4, k * 2))
        caption = str(pth) if frames is not None else Path(pth).name
        lines = [caption, f"{im.width}x{im.height} {k_txt}  {len(opaque_colors(im))} colours"]
        if info and str(pth) in info:
            lines.append(str(info[str(pth)]))
        items.append((big, lines))
    cols = max(1, min(cols, len(items)))
    rows = math.ceil(len(items) / cols)
    strips = [label_strip(cell, lines, size=label_size) for _, lines in items]
    cell_width = max(strip.width for strip in strips)
    strip_h = max(strip.height for strip in strips)
    pad = 8
    W = cols * (cell_width + pad) + pad
    H = rows * (cell + strip_h + pad) + pad
    sheet = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for i, (big, lines) in enumerate(items):
        x = pad + (i % cols) * (cell_width + pad)
        y = pad + (i // cols) * (cell + strip_h + pad)
        d.rectangle([x - 1, y - 1, x + cell, y + cell], outline=(180, 180, 180, 255))
        sheet.paste(big, (x + (cell - big.width) // 2, y + (cell - big.height) // 2))
        sheet.paste(strips[i], (x, y + cell))
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(p)
    return p
