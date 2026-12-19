"""Bundled palettes and palette file I/O (.hex, .gpl, .pal JASC, .txt paint.net, .json, .png)."""
from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path

from .img import flat_data, from_pixels, pixels

from PIL import Image, ImageDraw

from .color import RGB, parse_hex, to_hex

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
ALIASES = {"gb": "gameboy", "gb-4": "gameboy", "gb4": "gameboy", "dmg": "gameboy"}


def _dir():
    return resources.files("lnpx") / "palettes"


def bundled() -> list[str]:
    return sorted(p.name[:-5] for p in _dir().iterdir() if p.name.endswith(".json"))


def bundled_info(name: str) -> dict:
    slug = ALIASES.get(name.lower(), name.lower())
    f = _dir() / f"{slug}.json"
    if not f.is_file():
        raise KeyError(name)
    d = json.loads(f.read_text(encoding="utf-8"))
    d["slug"] = slug
    return d


def _dedupe(cols):
    seen, out = set(), []
    for c in cols:
        c = tuple(c[:3])
        if len(c) != 3 or any(not 0 <= v <= 255 for v in c):
            raise ValueError("invalid palette channel")
        if c not in seen:
            seen.add(c)
            out.append(c)
    if not out:
        raise ValueError("empty palette")
    return out


def read_file(path) -> list[RGB]:
    p = Path(path)
    ext = p.suffix.lower()
    if ext in (".ase", ".aseprite"):
        from . import ase_palette
        return _dedupe(ase_palette.read(p))
    if ext in (".png", ".gif", ".bmp", ".webp"):
        with Image.open(p) as im:
            rgba = im.convert("RGBA")
        cols = [px[:3] for px in flat_data(rgba) if px[3] > 0]
        return _dedupe(cols)
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    if ext == ".json":
        d = json.loads(text)
        cols = d["colors"] if isinstance(d, dict) else d
        if not isinstance(cols, list) or any(not isinstance(c, str) for c in cols):
            raise ValueError("JSON palette needs a list of hex strings")
        return _dedupe(parse_hex(c) for c in cols)
    lines = text.splitlines()
    if lines and lines[0].strip() == "GIMP Palette":
        out = []
        for ln in lines[1:]:
            s = ln.strip()
            if not s or s.startswith("#") or ":" in s.split()[0]:
                continue
            parts = s.split()
            if len(parts) >= 3 and all(x.isdigit() for x in parts[:3]):
                out.append(tuple(int(x) for x in parts[:3]))
        return _dedupe(out)
    if lines and lines[0].strip() == "JASC-PAL":
        if len(lines) < 3 or lines[1].strip() != "0100":
            raise ValueError("invalid JASC palette header")
        n = int(lines[2].strip())
        if n < 1 or len(lines) < n + 3:
            raise ValueError("invalid JASC palette entry count")
        out = [tuple(int(x) for x in ln.split()[:3]) for ln in lines[3:3 + n]]
        return _dedupe(out)
    out = []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith(";") or s.startswith("//"):
            continue
        tok = s.split()[0].rstrip(",")
        if _HEX_RE.match(tok):
            t = tok.lstrip("#")
            if len(t) == 8 and ext == ".txt":  # paint.net AARRGGBB
                t = t[2:]
            out.append(parse_hex(t[:6]))
    if not out:
        raise ValueError(f"no colours found in {p}")
    return _dedupe(out)


def load(spec: str) -> list[RGB]:
    """Bundled name, palette file path, or inline list '#000,#fff,...'."""
    if "," in spec:
        return _dedupe(parse_hex(c) for c in spec.split(","))
    if Path(spec).is_file():
        return read_file(spec)
    try:
        return [parse_hex(c) for c in bundled_info(spec)["colors"]]
    except KeyError:
        pass
    if "," in spec or _HEX_RE.match(spec.strip()):
        return _dedupe(parse_hex(c) for c in spec.split(",") if c.strip())
    raise ValueError(f"unknown palette {spec!r}: not a file, bundled name ({', '.join(bundled())}) or hex list")


def read_swap_map(path) -> dict[RGB, RGB]:
    def colour(value):
        if not isinstance(value, str) or not re.fullmatch(r"#?(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value):
            raise ValueError("swap colours must be 3- or 6-digit RGB hex strings")
        return parse_hex(value)

    def pairs_to_map(pairs):
        mapping = {}
        for source, target in pairs:
            rgb = colour(source)
            if rgb in mapping:
                raise ValueError(f"repeated swap source {source}")
            mapping[rgb] = colour(target)
        return mapping

    mapping = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs_to_map)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("swap map needs a nonempty JSON object")
    return mapping


def swap(im: Image.Image, mapping: dict[RGB, RGB]) -> tuple[Image.Image, int]:
    data = pixels(im)
    changed = 0
    for i, pixel in enumerate(data):
        rgb, alpha = pixel[:3], pixel[3]
        replacement = mapping.get(rgb, rgb)
        if alpha and replacement != rgb:
            data[i] = (*replacement, alpha)
            changed += 1
    return from_pixels(im.width, im.height, data), changed


def write_file(cols: list[RGB], path, name: str = "lnpx palette") -> Path:
    p = Path(path)
    ext = p.suffix.lower()
    p.parent.mkdir(parents=True, exist_ok=True)
    if ext in (".ase", ".aseprite"):
        from . import ase_palette
        ase_palette.write(p, cols)
    elif ext == ".gpl":
        body = [f"GIMP Palette", f"Name: {name}", "Columns: 8", "#"]
        body += [f"{r:3d} {g:3d} {b:3d}\t{to_hex((r, g, b))}" for r, g, b in cols]
        p.write_text("\n".join(body) + "\n", encoding="utf-8")
    elif ext == ".pal":
        body = ["JASC-PAL", "0100", str(len(cols))] + [f"{r} {g} {b}" for r, g, b in cols]
        p.write_text("\r\n".join(body) + "\r\n", encoding="ascii")
    elif ext == ".txt":
        body = [f"; {name}", f"; {len(cols)} colours (paint.net)"] + ["FF%02X%02X%02X" % c for c in cols]
        p.write_text("\n".join(body) + "\n", encoding="utf-8")
    elif ext == ".json":
        p.write_text(json.dumps({"name": name, "colors": [to_hex(c) for c in cols]}, indent=1) + "\n", encoding="utf-8")
    elif ext == ".png":
        if not cols:
            raise ValueError("cannot write an empty swatch image")
        im = Image.new("RGB", (len(cols), 1))
        im.putdata(cols)
        im.save(p)
    else:  # .hex (Lospec) and anything else
        p.write_text("\n".join(to_hex(c)[1:] for c in cols) + "\n", encoding="utf-8")
    return p


def swatch(cols: list[RGB], cell: int = 24, columns: int = 8, labels: bool = True) -> Image.Image:
    from .img import font
    columns = max(1, min(columns, len(cols)))
    rows = (len(cols) + columns - 1) // columns
    lh = 12 if labels else 0
    im = Image.new("RGB", (columns * cell * 2 if labels else columns * cell, rows * (cell + lh)), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f = font(10)
    w = cell * 2 if labels else cell
    for i, c in enumerate(cols):
        x, y = (i % columns) * w, (i // columns) * (cell + lh)
        d.rectangle([x, y, x + w - 2, y + cell - 1], fill=tuple(c))
        if labels:
            d.text((x + 1, y + cell), to_hex(c), fill=(0, 0, 0), font=f)
    return im


def ramp(base: RGB, steps: int, hue_step: float) -> list[RGB]:
    """Interpolate an OKLCH shadow and highlight through the supplied midtone."""
    from .color import oklch, oklch_to_rgb
    if not 2 <= steps <= 32:
        raise ValueError("a ramp needs 2–32 steps")
    light, chroma, hue = oklch(base)
    colors = []
    for index in range(steps):
        t = 2 * index / (steps - 1) - 1
        delta = min(0.32, light) if t < 0 else min(0.32, 1 - light)
        shifted = hue + hue_step * (index - (steps - 1) / 2)
        colors.append(oklch_to_rgb(light + delta * t, chroma * (1 - 0.55 * abs(t)), shifted))
    return colors


def ramp_metrics(colors: list[RGB]) -> dict:
    from .color import oklch
    if len(colors) < 2:
        raise ValueError("need at least two ramp colours")
    samples = [oklch(c) for c in colors]
    light_steps = [b[0] - a[0] for a, b in zip(samples, samples[1:])]
    hue_steps = [round((b[2] - a[2] + 180) % 360 - 180, 1) if min(a[1], b[1]) > .01 else None
                 for a, b in zip(samples, samples[1:])]
    chroma = [c for _, c, _ in samples]
    return {"increasing_lightness": min(light_steps) > 0, "min_lightness_step": round(min(light_steps), 3),
            "hue_steps": hue_steps, "chroma_peak_index": chroma.index(max(chroma))}
