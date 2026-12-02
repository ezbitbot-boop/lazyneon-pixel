"""Row-major bitmap glyphs and single-page, unpacked BMFont text descriptors."""
import os
import shlex
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from PIL import Image

from .img import open_rgba
from .sheet import frame_grid


@dataclass(frozen=True)
class Glyph:
    id: int
    x: int
    y: int
    width: int
    height: int
    xoffset: int
    yoffset: int
    xadvance: int


def measure(sheet, cell, chars, proportional):
    w, h, cols, rows = frame_grid(sheet.size, cell, None, None, 0, 0)
    if not chars or len(chars) > cols * rows or len(set(chars)) != len(chars) or "\n" in chars:
        raise ValueError("give one unique character per assigned cell in row-major order")
    alpha = sheet.getchannel("A")
    glyphs = {}
    for i, char in enumerate(chars):
        x, y = (i % cols) * w, (i // cols) * h
        box = alpha.crop((x, y, x+w, y+h)).getbbox()
        left, top, right, bottom = box or (0, 0, 0, 0)
        width = right - left
        advance = w
        if proportional:
            advance = width + 1 if box else max(1, w // 2)
        glyphs[char] = Glyph(ord(char), x+left, y+top, width, bottom-top, 0 if proportional else left, top, advance)
    return glyphs


def export(path, output, sheet, glyphs, line_height):
    if path.resolve() == output.resolve() or output.suffix.lower() != ".fnt":
        raise ValueError("choose a separate .fnt output for the descriptor")
    page = Path(os.path.relpath(path, output.parent)).as_posix()
    if any(c in page for c in '"\r\n'):
        raise ValueError("BMFont page names cannot contain quotes or line breaks")
    lines = [
        f'info face="Bitmap" size={line_height} bold=0 italic=0 charset="" unicode=1 stretchH=100 '
        'smooth=0 aa=1 padding=0,0,0,0 spacing=0,0 outline=0',
        f'common lineHeight={line_height} base={line_height} scaleW={sheet.width} scaleH={sheet.height} '
        'pages=1 packed=0 alphaChnl=0 redChnl=0 greenChnl=0 blueChnl=0',
        f'page id=0 file="{page}"',
        f'chars count={len(glyphs)}',
    ]
    metrics = [asdict(g) for g in glyphs.values()]
    for glyph in metrics:
        record = " ".join(f"{k}={v}" for k, v in glyph.items())
        lines.append(f"char {record} page=0 chnl=15")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"output": str(output), "page": page, "line_height": line_height, "glyphs": metrics}


def load(path):
    records = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        parts = shlex.split(line)
        if parts:
            records.setdefault(parts[0], []).append(dict(s.split("=", 1) for s in parts[1:]))
    common, = records.get("common", [])
    page, = records.get("page", [])
    if (int(common["pages"]) != 1 or int(page["id"]) != 0 or int(common.get("packed", 0))
            or records.get("kerning")):
        raise ValueError("render supports one unpacked page without kerning pairs")
    sheet = open_rgba(path.parent / page["file"])
    height = int(common["lineHeight"])
    if height < 1 or sheet.size != (int(common["scaleW"]), int(common["scaleH"])):
        raise ValueError("invalid line height or texture dimensions")
    glyphs = {}
    for entry in records.get("char", []):
        g = Glyph(**{f.name: int(entry[f.name]) for f in fields(Glyph)})
        if not 0 <= g.id <= 0x10FFFF or 0xD800 <= g.id <= 0xDFFF:
            raise ValueError("glyph ID must be a Unicode scalar value")
        char = chr(g.id)
        if char in glyphs or int(entry["page"]) != 0 or int(entry["chnl"]) != 15:
            raise ValueError("duplicate glyph or unsupported page/channel")
        if (min(g.x, g.y, g.width, g.height) < 0 or g.x + g.width > sheet.width
                or g.y + g.height > sheet.height):
            raise ValueError("glyph rectangle outside the sheet")
        glyphs[char] = g
    chars, = records.get("chars", [])
    if not glyphs or len(glyphs) != int(chars["count"]):
        raise ValueError("glyph count differs from the descriptor")
    return sheet, glyphs, height


def render(sheet, glyphs, line_height, text):
    x = y = left = top = right = 0
    bottom = line_height
    placements = []
    for char in text:
        if char == "\n":
            x = 0
            y += line_height
            bottom = max(bottom, y + line_height)
            continue
        if char not in glyphs:
            raise ValueError(f"missing glyph U+{ord(char):04X}")
        g = glyphs[char]
        if g.width and g.height:
            px, py = x + g.xoffset, y + g.yoffset
            placements.append((g, px, py))
            left, top = min(left, px), min(top, py)
            right, bottom = max(right, px + g.width), max(bottom, py + g.height)
        x += g.xadvance
        left, right = min(left, x), max(right, x)
    size = max(1, right - left), bottom - top
    if Image.MAX_IMAGE_PIXELS and size[0] * size[1] > Image.MAX_IMAGE_PIXELS:
        raise ValueError("rendered text exceeds the Pillow pixel limit")
    out = Image.new("RGBA", size)
    for g, px, py in placements:
        out.alpha_composite(sheet, (px - left, py - top), (g.x, g.y, g.x + g.width, g.y + g.height))
    return out
