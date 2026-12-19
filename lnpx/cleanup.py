"""Pixel-level lint: stray pixels (specks/orphans), L-shaped doubles in 1px lines, jaggies, near-duplicate colours.

Definitions (a "colour" includes fully transparent; alpha is binarized at `threshold`):
- orphan: no 8-neighbour of the same colour.
- speck: an orphan where >= 6 of its 8 neighbours share one other colour (noise in a flat area). Fixed by default.
- double (L-corner): a pixel of a 1px line whose two same-colour neighbours are orthogonal 4-neighbours
  that also touch diagonally, so the line stays connected without it (Aseprite "pixel perfect").
  Long straight arms (>= 3 px both ways) are treated as deliberate corners and skipped.
- jaggy: in a monotone 1px line, a run length that breaks the run sequence (e.g. 3,3,1,3,3), the usual
  "clean lines" rule: runs should change monotonically or repeat a regular pattern.
- near-duplicate colours: pairs closer than `merge_de` (CIE76), usually leftovers of anti-aliasing.
"""
from __future__ import annotations

import math
from collections import Counter

from PIL import Image

from .color import lab, to_hex
from .img import from_pixels, pixels

N8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
CLEAR = (0, 0, 0, 0)


def _grid(im: Image.Image, threshold: int):
    w, h = im.size
    px = [(p[0], p[1], p[2], 255) if p[3] >= threshold else CLEAR for p in pixels(im)]
    return w, h, px


def _nbrs(px, w, h, x, y):
    out = []
    for dx, dy in N8:
        nx, ny = x + dx, y + dy
        if 0 <= nx < w and 0 <= ny < h:
            out.append(px[ny * w + nx])
    return out


def find_orphans(px, w, h):
    orphans, specks = [], []
    for y in range(h):
        for x in range(w):
            c = px[y * w + x]
            nb = _nbrs(px, w, h, x, y)
            if c in nb or not nb:
                continue
            if c == CLEAR:
                continue  # a single transparent hole is reported via specks only if surrounded
            orphans.append((x, y))
            top, n = Counter(nb).most_common(1)[0]
            if n >= 6 and len(nb) == 8:
                specks.append((x, y, top))
    # transparent pinholes inside an opaque area
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            if px[y * w + x] == CLEAR:
                nb = _nbrs(px, w, h, x, y)
                if CLEAR not in nb:
                    top, n = Counter(nb).most_common(1)[0]
                    if n >= 6:
                        specks.append((x, y, top))
    return orphans, specks


def _arm(px, w, h, x, y, dx, dy, c):
    n = 0
    x, y = x + dx, y + dy
    while 0 <= x < w and 0 <= y < h and px[y * w + x] == c:
        n += 1
        x, y = x + dx, y + dy
    return n


def is_double(px, w, h, x, y) -> bool:
    """b is removable from a 1px line: exactly two same-colour 4-neighbours a, c at a right angle, the
    2x2 corner between them empty (not a filled block) and nothing hanging off the opposite diagonal."""
    c = px[y * w + x]
    if c == CLEAR:
        return False

    def same(dx, dy):
        nx, ny = x + dx, y + dy
        return 0 <= nx < w and 0 <= ny < h and px[ny * w + nx] == c

    four = [(dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if same(dx, dy)]
    if len(four) != 2:
        return False
    (ax, ay), (bx, by) = four
    if ax == -bx and ay == -by:
        return False  # straight line through b
    dx, dy = ax + bx, ay + by  # diagonal between the two arms
    if same(dx, dy) or same(-dx, -dy):
        return False
    # long straight arms on both sides = a deliberate square corner
    return not (_arm(px, w, h, x, y, ax, ay, c) >= 3 and _arm(px, w, h, x, y, bx, by, c) >= 3)


def find_doubles(px, w, h):
    return [(x, y) for y in range(h) for x in range(w) if is_double(px, w, h, x, y)]


def _chains(px, w, h):
    """1px-line chains per colour: pixels with <= 2 same-colour 8-neighbours, split at junctions."""
    line = {}
    for y in range(h):
        for x in range(w):
            c = px[y * w + x]
            if c == CLEAR:
                continue
            nb = [(x + dx, y + dy) for dx, dy in N8 if 0 <= x + dx < w and 0 <= y + dy < h and px[(y + dy) * w + x + dx] == c]
            if len(nb) <= 2:
                line[(x, y)] = nb
    seen, chains = set(), []
    for start, nb in line.items():
        if start in seen:
            continue
        deg = [n for n in nb if n in line]
        if len(deg) == 2:
            continue  # start chains at endpoints; pure cycles are rare in sprites and skipped
        chain, cur, prev = [start], start, None
        seen.add(start)
        while True:
            nxt = [n for n in line[cur] if n in line and n != prev and n not in seen]
            if len(nxt) != 1:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            chain.append(cur)
        if len(chain) >= 5:
            chains.append(chain)
    return chains


def _runs(chain):
    """Split into monotone pieces and return (axis, [runs], [pixels per run]) for each piece."""
    pieces, cur = [], [chain[0]]
    sx = sy = 0
    for a, b in zip(chain, chain[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if (dx and sx and dx != sx) or (dy and sy and dy != sy):
            pieces.append(cur)
            cur, sx, sy = [a], 0, 0
        sx, sy = dx or sx, dy or sy
        cur.append(b)
    pieces.append(cur)
    out = []
    for p in pieces:
        if len(p) < 5:
            continue
        ex = abs(p[-1][0] - p[0][0])
        ey = abs(p[-1][1] - p[0][1])
        key = 1 if ex >= ey else 0  # horizontal runs share y
        runs, members = [], []
        for q in p:
            if members and members[-1][-1][key] == q[key]:
                members[-1].append(q)
            else:
                members.append([q])
        runs = [len(m) for m in members]
        out.append(("x" if key == 1 else "y", runs, members))
    return out


def find_jaggies(px, w, h):
    out = []
    for chain in _chains(px, w, h):
        for axis, runs, members in _runs(chain):
            for i in range(1, len(runs) - 1):
                r, a, b = runs[i], runs[i - 1], runs[i + 1]
                if not ((r > a and r > b) or (r < a and r < b)):
                    continue
                if max(abs(r - a), abs(r - b)) < 2 and min(a, b, r) > 1:
                    continue  # 2,3,2 style wobble on long runs is invisible at 1x
                periodic = (i >= 2 and runs[i - 2] == r) or (i + 2 < len(runs) and runs[i + 2] == r)
                if periodic:
                    continue
                out.append({"at": list(members[i][0]), "axis": axis, "runs": runs[max(0, i - 2):i + 3]})
    return out


def near_duplicates(px, merge_de: float):
    cnt = Counter(p for p in px if p != CLEAR)
    cols = sorted(cnt, key=lambda c: -cnt[c])
    pairs = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            d = math.dist(lab(a[:3]), lab(b[:3]))
            if d < merge_de:
                pairs.append((b, a, d))  # merge b (rarer) into a
    return pairs, cnt


def analyze(im: Image.Image, threshold: int = 128, merge_de: float = 3.0, palette=None) -> dict:
    w, h, px = _grid(im, threshold)
    orphans, specks = find_orphans(px, w, h)
    doubles = find_doubles(px, w, h)
    jag = find_jaggies(px, w, h)
    pairs, cnt = near_duplicates(px, merge_de)
    from .metrics import components
    mask = [[p != CLEAR for p in px[y*w:(y+1)*w]] for y in range(h)]
    groups = sorted(components(mask), key=len, reverse=True)
    fragments = []
    for group in groups[1:]:
        xs, ys = zip(*group)
        fragments.append({"pixels": len(group), "at": group[0], "bbox": [min(xs), min(ys), max(xs), max(ys)]})
    src = pixels(im)
    semi = [(i % w, i // w) for i, p in enumerate(src) if 0 < p[3] < 255]
    allowed = set(palette or ())
    off = [(i % w, i // w) for i, p in enumerate(src) if allowed and p[3] == 255 and p[:3] not in allowed]
    return {
        "size": [w, h],
        "colors": len(cnt),
        "semi_transparent_px": len(semi),
        "semi_transparent_positions": semi,
        "off_palette_positions": off,
        "detached_components": fragments,
        "orphans": len(orphans),
        "orphan_positions": orphans,
        "specks": [[x, y] for x, y, _ in specks],
        "doubles": [list(p) for p in doubles],
        "jaggies": jag,
        "near_duplicate_colors": [{"merge": to_hex(b), "into": to_hex(a), "de": round(d, 2)} for b, a, d in pairs],
    }


def fix(im: Image.Image, threshold: int = 128, merge_de: float = 3.0, specks: bool = True,
        doubles: bool = True, merge: bool = True, orphans: bool = False) -> tuple[Image.Image, dict]:
    """Apply safe fixes: binarize alpha, merge near-duplicate colours, remove specks and L-doubles."""
    w, h, px = _grid(im, threshold)
    log = {"merged": 0, "specks": 0, "doubles": 0, "orphans": 0}
    if merge:
        pairs, _ = near_duplicates(px, merge_de)
        remap = {}
        for b, a, _ in pairs:
            # Targets come first in frequency order. Chaining through one can exceed merge_de.
            if a not in remap:
                remap[b] = a
        if remap:
            px = [remap.get(p, p) for p in px]
            log["merged"] = len(remap)
    if specks:
        _, sp = find_orphans(px, w, h)
        for x, y, top in sp:
            px[y * w + x] = top
        log["specks"] = len(sp)
    if orphans:
        orph, _ = find_orphans(px, w, h)
        for x, y in orph:
            top = Counter(_nbrs(px, w, h, x, y)).most_common(1)[0][0]
            px[y * w + x] = top
        log["orphans"] = len(orph)
    if doubles:
        n = 0
        for x, y in find_doubles(px, w, h):
            if not is_double(px, w, h, x, y):  # an earlier removal changed this spot
                continue
            c = px[y * w + x]
            others = [q for q in _nbrs(px, w, h, x, y) if q != c]
            px[y * w + x] = Counter(others).most_common(1)[0][0] if others else CLEAR
            n += 1
        log["doubles"] = n
    return from_pixels(w, h, px), log

def overlay(im: Image.Image, report: dict) -> Image.Image:
    """Mark orphans magenta, specks red, doubles cyan and jaggies yellow."""
    from PIL import ImageDraw
    out = im.convert("RGBA")
    draw = ImageDraw.Draw(out)
    for part in report["detached_components"]:
        draw.rectangle(tuple(part["bbox"]), outline="lime")
    for key, color in [("orphan_positions", "magenta"), ("specks", "red"), ("doubles", "cyan")]:
        draw.point([tuple(xy) for xy in report[key]], fill=color)
    draw.point([tuple(j["at"]) for j in report["jaggies"]], fill="yellow")
    draw.point([tuple(p) for p in report["semi_transparent_positions"]], fill="orange")
    draw.point([tuple(p) for p in report["off_palette_positions"]], fill="blue")
    return out
