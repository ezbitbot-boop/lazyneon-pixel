"""`lnpx` command line. Every subcommand prints one JSON object on stdout (agents parse it)."""
from __future__ import annotations

import argparse
import json
import sys
import math
from pathlib import Path
from shlex import quote

from . import __version__
from .img import open_rgba, parse_size, save


def _emit(obj) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def _palette(spec):
    from .palettes import load
    return load(spec) if spec else None


def _out(args, default_suffix: str) -> Path:
    if getattr(args, "output", None):
        return Path(args.output)
    p = Path(args.image)
    return p.with_name(p.stem + default_suffix + ".png")


# ----------------------------------------------------------------------------- commands

def cmd_validate(a):
    from .palettes import load
    from .validate import Spec, validate
    from .color import to_hex
    spec = Spec.from_json(a.spec) if a.spec else Spec()
    for k in ("kind", "frames", "cols", "colors", "min_colors", "transparent", "seamless", "anim", "input", "ssim_min", "cvd", "cvd_threshold"):
        v = getattr(a, k)
        if v is not None:
            setattr(spec, k, v)
    if a.size:
        spec.size = parse_size(a.size)
    if a.palette:
        spec.palette = [to_hex(c) for c in load(a.palette)]
    if a.palette_exact:
        spec.palette_exact = True
    if a.no_color_check:
        spec.color_check = False
    if a.related:
        spec.related = a.related
    if a.allow_upscale:
        spec.allow_upscale = True
    res = validate(a.image, spec)
    if a.style and "size" in res:
        from .cleanup import analyze
        st = analyze(open_rgba(a.image))
        res["style"] = {k: (len(v) if isinstance(v, list) and k != "near_duplicate_colors" else v)
                        for k, v in st.items() if k in ("specks", "doubles", "jaggies", "near_duplicate_colors", "orphans")}
        if st["specks"] or st["near_duplicate_colors"]:
            res["fixes"].append({"check": "style", "problem": f"{len(st['specks'])} specks, {len(st['near_duplicate_colors'])} near-duplicate colours",
                                 "fix": "Remove noise pixels and merge near-identical shades.",
                                 "command": f"lnpx cleanup {quote(a.image)} --fix"})
    _emit(res)
    return 0 if res["pass"] else 1


def cmd_quantize(a):
    from .quantize import binarize_alpha, reduce
    from .color import to_hex
    from .palettes import write_file
    im = open_rgba(a.image)
    pal = _palette(a.palette)
    if pal is None and not a.colors:
        raise ValueError("quantize: give --colors N or --palette P")
    out, used = reduce(im, colors=a.colors, palette=pal, method=a.method, dither=a.dither, strength=a.strength,
                       space=a.space, threshold=a.alpha_threshold)
    p = save(out, _out(a, "_q"))
    if a.save_palette:
        write_file(used, a.save_palette)
    from .img import opaque_colors
    _emit({"output": str(p), "palette": [to_hex(c) for c in used], "colors_used": len(opaque_colors(out))})
    return 0


def cmd_dither(a):
    a.colors = a.colors if a.palette is None else None
    return cmd_quantize(a)


def cmd_palette(a):
    from . import palettes as P
    from .color import to_hex
    if a.action == "swap":
        if not a.target or not a.map:
            raise ValueError("palette swap needs IMAGE and --map FILE")
        source = Path(a.target)
        out, changed = P.swap(open_rgba(source), P.read_swap_map(a.map))
        path = save(out, a.output or source.with_name(source.stem + "_swap.png"))
        _emit({"output": str(path), "size": list(out.size), "changed_pixels": changed})
        return 0
    if a.map:
        raise ValueError("--map applies to palette swap")
    if a.action == "apply":
        from .quantize import remap
        if not a.palette or not a.target:
            raise ValueError("palette apply needs IMAGE and --palette")
        out = remap(open_rgba(a.target), P.load(a.palette))
        p = save(out, a.output or Path(a.target).with_name(Path(a.target).stem + "_palette.png"))
        _emit({"output": str(p), "size": list(out.size)})
        return 0
    if a.action in ("ramp", "lint"):
        from .color import parse_hex
        colors = P.ramp(parse_hex(a.target), a.steps, a.hue_step) if a.action == "ramp" else P.load(a.target)
        res = {"colors": [to_hex(c) for c in colors], **P.ramp_metrics(colors)}
        if a.output:
            res["output"] = str(P.write_file(colors, a.output))
        _emit(res)
        return 0
    if a.action == "list":
        _emit({"palettes": [{"name": n, "colors": len(P.bundled_info(n)["colors"]), "author": P.bundled_info(n)["author"]}
                            for n in P.bundled()]})
        return 0
    if a.action == "show":
        info = P.bundled_info(a.target) if a.target in P.bundled() or a.target.lower() in P.ALIASES else None
        cols = P.load(a.target)
        res = {"name": a.target, "colors": [to_hex(c) for c in cols]}
        if info:
            res.update(author=info["author"], source=info["source"], license_note=info["license_note"])
        if a.output:
            P.write_file(cols, a.output, name=a.target)
            res["output"] = a.output
        _emit(res)
        return 0
    if a.action == "extract":
        from .quantize import build_palette, weighted_colors
        im = open_rgba(a.target)
        cols = build_palette(im, a.colors, a.method) if a.colors else [c for c, _ in sorted(weighted_colors(im), key=lambda t: -t[1])]
        res = {"colors": [to_hex(c) for c in cols]}
        if a.output:
            P.write_file(cols, a.output)
            res["output"] = a.output
        _emit(res)
        return 0
    raise ValueError(f"unknown palette action {a.action}")


def cmd_contrast(a):
    from itertools import combinations
    from .color import contrast, parse_hex, to_hex
    if not 1 <= a.minimum <= 21:
        raise ValueError("minimum contrast must be between 1 and 21")
    if a.palette:
        if a.colors:
            raise ValueError("choose a pair of colours or --palette")
        colors = _palette(a.palette)
    elif len(a.colors) == 2:
        colors = [parse_hex(value) for value in a.colors]
    else:
        raise ValueError("give two hex colours or --palette")
    if len(colors) < 2:
        raise ValueError("contrast needs at least two colours")
    pairs = []
    for fg, bg in combinations(colors, 2):
        ratio = contrast(fg, bg)
        pairs.append({"colors": [to_hex(fg), to_hex(bg)], "ratio": round(ratio, 4), "pass": ratio >= a.minimum})
    passed = all(p["pass"] for p in pairs)
    _emit({"pass": passed, "minimum": a.minimum, "pairs": pairs})
    return 0 if passed else 1


def cmd_downscale(a):
    from .downscale import downscale, snap
    im = open_rgba(a.image)
    info = {}
    if a.auto:
        out, g = snap(im, method=a.method or "mode")
        info["grid"] = g
    elif a.size or a.factor:
        out = downscale(im, parse_size(a.size) if a.size else None, a.factor, a.method or "kcentroid")
    else:
        raise ValueError("downscale: give --size WxH, --factor K or --auto")
    if a.colors or a.palette:
        from .quantize import reduce
        out, used = reduce(out, colors=a.colors, palette=_palette(a.palette), dither=a.dither, strength=a.strength)
        from .color import to_hex
        info["palette"] = [to_hex(c) for c in used]
    p = save(out, _out(a, "_px"))
    _emit({"output": str(p), "size": list(out.size), **info})
    return 0


def cmd_grid(a):
    from .downscale import detect_grid
    from .metrics import detect_integer_grid
    im = open_rgba(a.image)
    exact = detect_integer_grid(im)
    res = {"size": list(im.size), "integer_upscale": exact[0] if exact else None, "detected": detect_grid(im)}
    _emit(res)
    return 0


def cmd_cleanup(a):
    from .cleanup import analyze, fix
    im = open_rgba(a.image)
    rep = analyze(im, a.alpha_threshold, a.merge_de, _palette(a.palette))
    if a.fix:
        out, log = fix(im, a.alpha_threshold, a.merge_de, specks=not a.keep_specks, doubles=not a.keep_doubles,
                       merge=not a.keep_colors, orphans=a.orphans)
        p = save(out, _out(a, "_clean"))
        rep["fixed"] = log
        rep["output"] = str(p)
    if a.overlay:
        from .cleanup import overlay
        rep["overlay"] = str(save(overlay(im, rep), a.overlay))
    rep["specks_count"] = len(rep["specks"])
    rep["doubles_count"] = len(rep["doubles"])
    rep["jaggies_count"] = len(rep["jaggies"])
    _emit(rep)
    return 0


def cmd_upscale(a):
    from .upscale import upscale
    out = upscale(open_rgba(a.image), a.method, a.scale)
    p = save(out, _out(a, f"_{a.method}"))
    _emit({"output": str(p), "size": list(out.size)})
    return 0


def cmd_rotate(a):
    from .upscale import rotate
    out = rotate(open_rgba(a.image), a.angle, a.method, expand=not a.no_expand)
    p = save(out, _out(a, f"_rot{int(a.angle)}"))
    _emit({"output": str(p), "size": list(out.size)})
    return 0


def _frames_from(a):
    from .sheet import frames_of
    imgs = [open_rgba(p) for p in a.images]
    if len(imgs) > 1 and (a.frame or a.frames):
        raise ValueError("--frame and --frames apply to a single sheet")
    if len(imgs) == 1:
        return frames_of(imgs[0], parse_size(a.frame) if a.frame else None, a.frames)
    return imgs


def cmd_sheet(a):
    from . import sheet as S
    if a.action == "timing":
        from .atlas import timing
        if len(a.images) != 1:
            raise ValueError("sheet timing needs one Aseprite JSON file")
        result = timing(a.images[0], a.min_ms, a.max_ms, a.tick_ms)
        _emit(result)
        return 0 if result["pass"] else 1
    if any(value is not None for value in (a.min_ms, a.max_ms, a.tick_ms)):
        raise ValueError("--min-ms, --max-ms and --tick-ms apply to sheet timing")
    if a.action in ("export", "validate"):
        from . import atlas
        if len(a.images) != 1:
            raise ValueError("give one sheet for export or one metadata file for validate")
        path = Path(a.images[0])
        if a.action == "validate":
            result = atlas.validate(path, a.texture, a.format, parse_size(a.frame) if a.frame else None,
                                    a.margin, a.spacing, a.frames)
            _emit(result)
            return 0 if result["pass"] else 1
        if not a.frame:
            raise ValueError("sheet export requires --frame WxH")
        _emit(atlas.export(path, a.output or path.with_suffix(".json"), parse_size(a.frame),
                           a.format or "aseprite", a.layout, a.frames, a.duration, a.tag, a.margin, a.spacing))
        return 0
    if a.action == "split":
        if len(a.images) != 1:
            raise ValueError("split takes one sheet")
        im = open_rgba(a.images[0])
        fr = S.split(im, parse_size(a.frame) if a.frame else None, a.cols, a.rows, a.margin, a.spacing, not a.keep_empty)
        d = Path(a.output or Path(a.images[0]).with_suffix(""))
        d.mkdir(parents=True, exist_ok=True)
        stem = Path(a.images[0]).stem
        paths = [str(save(f, d / f"{stem}_{i:02d}.png")) for i, f in enumerate(fr)]
        _emit({"frames": paths, "count": len(paths)})
        return 0
    if a.action == "join":
        out = S.join([open_rgba(p) for p in a.images], a.cols, a.spacing, a.margin)
        p = save(out, a.output or "sheet.png")
        _emit({"output": str(p), "size": list(out.size), "frames": len(a.images)})
        return 0
    frames = _frames_from(a)
    if a.action == "align":
        fr, shifts = S.align(frames, a.anchor, a.ref)
        out = S.join(fr, a.cols)
        p = save(out, a.output or a.images[0])
        _emit({"output": str(p), "shifts": shifts})
        return 0
    if a.action == "preview":
        out = a.output or str(Path(a.images[0]).with_suffix("")) + "_preview.gif"
        p = S.preview(frames, out, a.scale, a.fps, None, a.bg, not a.no_labels, a.name or Path(a.images[0]).stem)
        _emit({"output": str(p), "frames": len(frames), "scale": a.scale, "fps": a.fps})
        return 0
    if a.action == "strip":
        img = S.strip_preview(frames, a.scale, a.bg, not a.no_labels, a.onion)
        p = save(img, a.output or str(Path(a.images[0]).with_suffix("")) + "_strip.png")
        _emit({"output": str(p), "frames": len(frames)})
        return 0
    raise ValueError(f"unknown sheet action {a.action}")


def cmd_preview(a):
    from . import sheet
    frames = _frames_from(a)
    kind = a.format or ("apng" if a.output and Path(a.output).suffix.lower() in (".png", ".apng") else "gif")
    if a.onion and kind != "contact":
        raise ValueError("--onion requires --format contact")
    source = Path(a.images[0])
    suffix = {"contact": ".png", "gif": ".gif", "apng": ".apng"}[kind]
    path = Path(a.output) if a.output else source.with_name(source.stem + "_preview" + suffix)
    allowed = (".apng", ".png") if kind == "apng" else (suffix,)
    if path.suffix.lower() not in allowed:
        raise ValueError(f"{kind} preview requires output ending in {', '.join(allowed)}")
    if kind == "contact":
        names = [Path(image).name for image in a.images]
        if len(names) != len(frames):
            names = [f"{source.stem} {i+1}/{len(frames)}" for i in range(len(frames))]
        sheet.contact(names, path, a.cell, a.cols, a.bg, frames=frames, onion_skin=a.onion)
    else:
        sheet.preview(frames, path, a.scale, a.fps, bg=a.bg, labels=not a.no_labels, name=a.name or source.stem)
    _emit({"output": str(path), "format": kind, "frames": len(frames)})
    return 0


def cmd_contact(a):
    from .sheet import contact
    info = None
    if a.validate:
        from .validate import Spec, validate
        spec = Spec.from_json(a.validate)
        info = {}
        for pth in a.images:
            r = validate(pth, spec)
            info[str(pth)] = "PASS" if r["pass"] else "FAIL " + ",".join(r["failed"])
    p = contact(a.images, a.output, a.cell, a.cols, a.bg, info)
    _emit({"output": str(p), "images": len(a.images), **({"status": info} if info else {})})
    return 0


def cmd_tile(a):
    from . import tile as T
    im = open_rgba(a.image)
    if a.action == "template":
        if not a.frame:
            raise ValueError("template needs --frame WxH")
        masks = json.loads(Path(a.masks).read_text(encoding="utf-8")) if a.masks else None
        res = T.check_template(im, parse_size(a.frame), a.template, masks)
        _emit(res)
        return 0 if res["pass"] else 1
    if a.action == "check":
        res = T.seams(im, a.axes)
        _emit(res)
        return 0 if res["pass"] else 1
    if a.action == "preview":
        out = T.wrap_preview(im, a.nx, a.ny, a.scale, a.grid)
        p = save(out, _out(a, f"_{a.nx}x{a.ny}"))
        _emit({"output": str(p), "size": list(out.size), "seams": T.seams(im, a.axes)})
        return 0
    if a.action == "offset":
        out = T.offset(im, a.dx, a.dy)
        p = save(out, _out(a, "_offset"))
        _emit({"output": str(p)})
        return 0
    raise ValueError(f"unknown tile action {a.action}")


def cmd_bg(a):
    from . import bg as B
    im = open_rgba(a.image)
    info = {}
    if a.action == "remove":
        out, info = B.remove(im, a.color, a.tolerance, not a.global_)
    elif a.action == "binarize":
        out = B.binarize(im, a.alpha_threshold)
    elif a.action == "fill":
        out = B.fill(im, a.color or "#000000", a.alpha_threshold)
    else:
        raise ValueError(f"unknown bg action {a.action}")
    p = save(out, _out(a, f"_{a.action}"))
    _emit({"output": str(p), **info})
    return 0


def cmd_outline(a):
    from .color import parse_hex
    from .outline import outline
    if a.palette and not a.selout:
        raise ValueError("--palette requires --selout")
    color = None if a.selout else parse_hex(a.color or "#000")
    out = outline(open_rgba(a.image), a.position, a.diagonal, color, _palette(a.palette))
    _emit({"output": str(save(out, _out(a, "_outline"))), "size": list(out.size)})
    return 0

def cmd_cvd(a):
    from . import cvd
    from .img import visible_colors
    im = open_rgba(a.image) if a.image else None
    if im is None and (not a.palette or a.output):
        raise ValueError("give an image or a palette; a preview needs an image")
    colors = _palette(a.palette) if a.palette else visible_colors(im)
    result = cvd.report(colors, a.mode, a.threshold)
    if a.output:
        result["output"] = str(save(cvd.preview(im, a.mode), a.output))
    _emit(result)
    return 0 if result["pass"] else 1

def cmd_normalmap(a):
    from .lighting import normalmap
    im = open_rgba(a.image)
    source = open_rgba(a.height or a.mask) if a.height or a.mask else im
    out = normalmap(im, source, bool(a.mask), a.strength, a.smooth)
    _emit({"output": str(save(out, _out(a, "_normal"))), "size": list(out.size), "quantized": not a.smooth})
    return 0

def cmd_light(a):
    from .lighting import light
    out = light(open_rgba(a.image), open_rgba(a.normal), a.direction, _palette(a.palette))
    _emit({"output": str(save(out, _out(a, "_lit"))), "size": list(out.size), "direction": a.direction})
    return 0

def cmd_iso(a):
    from .iso import check
    result = check(open_rgba(a.image), a.mode, parse_size(a.footprint) if a.footprint else None)
    _emit(result)
    return 0 if result["pass"] else 1

def cmd_font(a):
    from . import bitmap_font as font
    path = Path(a.image)
    if a.action == "render" and path.suffix.lower() == ".fnt":
        if a.cell or a.chars is not None or a.proportional:
            raise ValueError("a .fnt descriptor already specifies the glyph metrics")
        sheet, glyphs, height = font.load(path)
    else:
        if not a.cell or a.chars is None:
            raise ValueError("a glyph sheet requires --cell WxH and --chars in row-major order")
        sheet = open_rgba(path)
        cell = parse_size(a.cell)
        height = cell[1]
        glyphs = font.measure(sheet, cell, a.chars, a.proportional)
    if a.action == "export":
        output = Path(a.output) if a.output else path.with_suffix(".fnt")
        _emit(font.export(path, output, sheet, glyphs, height))
    else:
        out = font.render(sheet, glyphs, height, a.text)
        _emit({"output": str(save(out, _out(a, "_text"))), "size": list(out.size)})
    return 0

def cmd_route(a):
    from .routing import route
    _emit(route(" ".join(a.task), quality=a.quality, paid_opt_in=a.paid))
    return 0


def cmd_tools(a):
    from .tools_manifest import manifest
    _emit(manifest())
    return 0


# ----------------------------------------------------------------------------- parser

class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def finite_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise argparse.ArgumentTypeError("expected a finite number")
    return number


def alpha_threshold(value):
    n = int(value)
    if not 0 <= n <= 255:
        raise argparse.ArgumentTypeError("alpha threshold must be between 0 and 255")
    return n


def positive_int(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return n


def build_parser() -> argparse.ArgumentParser:
    ap = JsonParser(prog="lnpx", description="LazyNeon Pixel: pixel-art validation and processing tools.")
    ap.add_argument("--version", action="version", version=f"lnpx {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="hard-gate check (benchmark scorer gates) + fix list; exit 1 on failure")
    v.add_argument("image")
    v.add_argument("--spec", help="JSON spec file (fields: kind,size,frames,cols,colors,palette,transparent,seamless,anim,input)")
    v.add_argument("--kind", choices=["any", "sprite", "icon", "items", "tile", "photo"])
    v.add_argument("--size", help="per-frame canvas WxH")
    v.add_argument("--frames", type=positive_int)
    v.add_argument("--cols", type=positive_int, help="frames per row for grid sheets (default: one row)")
    v.add_argument("--colors", type=positive_int, help="max distinct opaque colours")
    v.add_argument("--min-colors", type=int)
    v.add_argument("--palette", help="bundled name, palette file or '#hex,#hex'")
    v.add_argument("--palette-exact", action="store_true", help="require 100%% exact palette membership")
    v.add_argument("--transparent", choices=["require", "forbid"])
    v.add_argument("--seamless", choices=["x", "y", "xy"])
    v.add_argument("--anim", choices=["idle", "walk", "attack"])
    v.add_argument("--input", help="photo source image (kind=photo)")
    v.add_argument("--ssim-min", type=finite_number)
    v.add_argument("--no-color-check", action="store_true")
    v.add_argument("--allow-upscale", action="store_true", help="accept a clean integer upscale (lenient)")
    v.add_argument("--style", action="store_true", help="also report specks, L-doubles, jaggies, near-duplicate colours")
    v.add_argument("--related", action="append", help="compare the first pose to another native sprite sheet (repeatable)")
    v.add_argument("--cvd", nargs="?", const="all", choices=["all", "protan", "deutan", "tritan"],
                   help="require palette separation under simulated colour vision (default: all three modes)")
    v.add_argument("--cvd-threshold", type=finite_number, help="minimum simulated CIE76 distance (default 5)")
    v.set_defaults(fn=cmd_validate)

    def quant_args(p, palette_required=False):
        p.add_argument("image")
        p.add_argument("-o", "--output")
        p.add_argument("--colors", type=positive_int)
        p.add_argument("--palette", required=palette_required)
        p.add_argument("--method", default="kmeans", choices=["kmeans", "mediancut", "octree"])
        p.add_argument("--space", default="oklab", choices=["oklab", "lab", "rgb"])
        p.add_argument("--strength", type=finite_number, default=1.0)
        p.add_argument("--alpha-threshold", type=alpha_threshold, default=128)
        p.add_argument("--save-palette", help="also write the palette (.hex .gpl .pal .txt .json .png)")

    q = sub.add_parser("quantize", help="reduce to N colours or snap to a palette (optional dithering)")
    quant_args(q)
    q.add_argument("--dither", default="none")
    q.set_defaults(fn=cmd_quantize)

    d = sub.add_parser("dither", help="dither onto a palette: checker, bayer2/4/8, floyd-steinberg, atkinson, sierra-lite, jjn, none")
    quant_args(d)
    d.add_argument("--dither", "--algo", dest="dither", default="bayer4", help="pattern or diffusion algorithm, e.g. checker")
    d.set_defaults(fn=cmd_dither)

    pl = sub.add_parser("palette", help="list/show bundled palettes, extract or convert palette files")
    pl.add_argument("action", choices=["list", "show", "extract", "apply", "swap", "ramp", "lint"])
    pl.add_argument("target", nargs="?", default="")
    pl.add_argument("-o", "--output")
    pl.add_argument("--colors", type=positive_int)
    pl.add_argument("--method", default="kmeans", choices=["kmeans", "mediancut", "octree"])
    pl.add_argument("--palette", help="target palette for apply")
    pl.add_argument("--map", help="JSON object mapping exact RGB colours for swap")
    pl.add_argument("--steps", type=positive_int, default=5)
    pl.add_argument("--hue-step", type=finite_number, default=20, help="degrees per ramp step")
    pl.set_defaults(fn=cmd_palette)

    ds = sub.add_parser("downscale", help="photo or fake-pixel image -> true pixel grid (edge-preserving)")
    ds.add_argument("image")
    ds.add_argument("-o", "--output")
    ds.add_argument("--size")
    ds.add_argument("--factor", type=finite_number)
    ds.add_argument("--auto", action="store_true", help="detect the pixel grid and snap to it")
    ds.add_argument("--method", choices=["kcentroid", "mode", "median", "box", "center"],
                    help="default: kcentroid for --size/--factor, mode for --auto")
    ds.add_argument("--colors", type=positive_int)
    ds.add_argument("--palette")
    ds.add_argument("--dither", default="none")
    ds.add_argument("--strength", type=finite_number, default=1.0)
    ds.set_defaults(fn=cmd_downscale)

    dg = sub.add_parser("degrid", help="restore the detected native grid, optionally snapping to a palette")
    dg.add_argument("image")
    dg.add_argument("-o", "--output")
    dg.add_argument("--palette")
    dg.add_argument("--method", choices=["mode", "center", "kcentroid"], default="mode")
    dg.set_defaults(fn=cmd_downscale, auto=True, colors=None, dither="none", strength=1.0)

    contrast = sub.add_parser("contrast", help="check a colour pair or every pair in a palette")
    contrast.add_argument("colors", nargs="*", help="two sRGB hex colours")
    contrast.add_argument("--palette")
    contrast.add_argument("--minimum", type=finite_number, default=4.5)
    contrast.set_defaults(fn=cmd_contrast)

    g = sub.add_parser("grid", help="detect the pixel grid (cell size/offset) of an upscaled or AI-made image")
    g.add_argument("image")
    g.set_defaults(fn=cmd_grid)

    c = sub.add_parser("cleanup", help="find specks/orphans, L-doubles, jaggies, near-duplicate colours; --fix to repair")
    c.add_argument("image")
    c.add_argument("-o", "--output")
    c.add_argument("--palette", help="also locate opaque pixels outside this palette")
    c.add_argument("--overlay", help="write a marked copy of the source PNG")
    c.add_argument("--fix", action="store_true")
    c.add_argument("--merge-de", type=finite_number, default=3.0)
    c.add_argument("--alpha-threshold", type=alpha_threshold, default=128)
    c.add_argument("--orphans", action="store_true", help="also replace every orphan (aggressive)")
    c.add_argument("--keep-specks", action="store_true")
    c.add_argument("--keep-doubles", action="store_true")
    c.add_argument("--keep-colors", action="store_true")
    c.set_defaults(fn=cmd_cleanup)

    u = sub.add_parser("upscale", help="nearest / scale2x / scale3x / scale4x")
    u.add_argument("image")
    u.add_argument("-o", "--output")
    u.add_argument("--method", default="nearest", choices=["nearest", "scale2x", "epx", "scale3x", "scale4x"])
    u.add_argument("--scale", type=positive_int, default=2)
    u.set_defaults(fn=cmd_upscale)

    r = sub.add_parser("rotate", help="rotate without new colours (RotSprite-style or nearest)")
    r.add_argument("image")
    r.add_argument("-o", "--output")
    r.add_argument("--angle", type=finite_number, required=True, help="degrees, counter-clockwise")
    r.add_argument("--method", default="rotsprite", choices=["rotsprite", "nearest"])
    r.add_argument("--no-expand", action="store_true")
    r.set_defaults(fn=cmd_rotate)

    s = sub.add_parser("sheet", help="split / join / align / preview (GIF/APNG) / strip")
    s.add_argument("action", choices=["split", "join", "align", "preview", "strip", "export", "validate", "timing"])
    s.add_argument("images", nargs="+")
    s.add_argument("-o", "--output")
    s.add_argument("--frame", help="frame WxH")
    s.add_argument("--frames", type=positive_int)
    s.add_argument("--cols", type=positive_int)
    s.add_argument("--rows", type=positive_int)
    s.add_argument("--margin", type=int, default=0)
    s.add_argument("--spacing", type=int, default=0)
    s.add_argument("--keep-empty", action="store_true")
    s.add_argument("--anchor", default="bottom", choices=["bottom", "center", "bottom-only"])
    s.add_argument("--ref", type=int, default=0, help="reference frame index for align")
    s.add_argument("--scale", type=positive_int, default=4)
    s.add_argument("--fps", type=finite_number, default=8.0)
    s.add_argument("--bg", default="checker", help="checker, none or #rrggbb")
    s.add_argument("--no-labels", action="store_true")
    s.add_argument("--name")
    s.add_argument("--onion", action="store_true")
    s.add_argument("--format", choices=["aseprite", "texturepacker"], help="atlas metadata dialect")
    s.add_argument("--layout", choices=["hash", "array"], default="hash")
    s.add_argument("--duration", type=positive_int, default=100, help="Aseprite frame duration in ms")
    s.add_argument("--min-ms", type=positive_int, help="minimum allowed duration for sheet timing")
    s.add_argument("--max-ms", type=positive_int, help="maximum allowed duration for sheet timing")
    s.add_argument("--tick-ms", type=positive_int, help="require whole multiples of this playback tick")
    s.add_argument("--tag", help="Aseprite animation name for this sequence")
    s.add_argument("--texture", help="override meta.image when validating metadata")
    s.set_defaults(fn=cmd_sheet)

    pv = sub.add_parser("preview", help="render a GIF, APNG or labelled contact sheet")
    pv.add_argument("images", nargs="+")
    pv.add_argument("-o", "--output")
    pv.add_argument("--format", choices=["gif", "apng", "contact"])
    pv.add_argument("--onion", action="store_true", help="overlay adjacent poses in a contact sheet")
    pv.add_argument("--frame", help="cell WxH for a sheet")
    pv.add_argument("--frames", type=positive_int, help="frame count (single row if --frame omitted)")
    pv.add_argument("--fps", type=finite_number, default=8)
    pv.add_argument("--scale", type=positive_int, default=4)
    pv.add_argument("--cell", type=positive_int, default=192, help="contact thumbnail size")
    pv.add_argument("--cols", type=positive_int, default=4, help="contact sheet columns")
    pv.add_argument("--bg", default="checker")
    pv.add_argument("--name")
    pv.add_argument("--no-labels", action="store_true", help="omit animation labels")
    pv.set_defaults(fn=cmd_preview)

    ct = sub.add_parser("contact", help="contact sheet of images with readable labels")
    ct.add_argument("images", nargs="+")
    ct.add_argument("-o", "--output", required=True)
    ct.add_argument("--cell", type=positive_int, default=192)
    ct.add_argument("--cols", type=positive_int, default=4)
    ct.add_argument("--bg", default="checker")
    ct.add_argument("--validate", help="spec JSON: add PASS/FAIL per image")
    ct.set_defaults(fn=cmd_contact)

    t = sub.add_parser("tile", help="seam check / wrap preview (3x3) / half offset")
    t.add_argument("action", choices=["check", "preview", "offset", "template"])
    t.add_argument("image")
    t.add_argument("-o", "--output")
    t.add_argument("--axes", default="xy", choices=["x", "y", "xy"])
    t.add_argument("--nx", type=positive_int, default=3)
    t.add_argument("--ny", type=positive_int, default=3)
    t.add_argument("--scale", type=positive_int, default=2)
    t.add_argument("--grid", action="store_true")
    t.add_argument("--dx", type=int)
    t.add_argument("--dy", type=int)
    t.add_argument("--template", type=int, choices=[16, 47], default=16)
    t.add_argument("--frame", help="tile cell WxH for template check")
    t.add_argument("--masks", help="JSON array of mask IDs in row-major order")
    t.set_defaults(fn=cmd_tile)

    b = sub.add_parser("bg", help="remove a flat background / binarize alpha / fill transparency")
    b.add_argument("action", choices=["remove", "binarize", "fill"])
    b.add_argument("image")
    b.add_argument("-o", "--output")
    b.add_argument("--color")
    b.add_argument("--tolerance", type=finite_number, default=10.0, help="CIE76 dE")
    b.add_argument("--global", dest="global_", action="store_true", help="remove the colour everywhere, not only connected to the border")
    b.add_argument("--alpha-threshold", type=alpha_threshold, default=128)
    b.set_defaults(fn=cmd_bg)

    ol = sub.add_parser("outline", help="draw a one-pixel silhouette outline")
    ol.add_argument("image")
    ol.add_argument("-o", "--output")
    ol.add_argument("--position", choices=["inner", "outer"], default="outer")
    style = ol.add_mutually_exclusive_group()
    style.add_argument("--color", help="solid outline colour (default black)")
    style.add_argument("--selout", action="store_true", help="shade the adjacent fill colour")
    ol.add_argument("--palette", help="select a darker palette colour for selout")
    ol.add_argument("--diagonal", action="store_true", help="include diagonal neighbours")
    ol.set_defaults(fn=cmd_outline)

    cv = sub.add_parser("cvd", help="simulate colour vision and report palette pairs below a CIE76 threshold")
    cv.add_argument("image", nargs="?")
    cv.add_argument("--palette", help="check these colours instead of the visible image colours")
    cv.add_argument("--mode", choices=["protan", "deutan", "tritan"], default="deutan")
    cv.add_argument("--threshold", type=finite_number, default=5.0)
    cv.add_argument("-o", "--output", help="save the simulated image")
    cv.set_defaults(fn=cmd_cvd)

    nm = sub.add_parser("normalmap", help="generate a Sobel normal map from a height source")
    nm.add_argument("image")
    nm.add_argument("-o", "--output")
    height = nm.add_mutually_exclusive_group()
    height.add_argument("--height", help="use this same-size image's luma as height")
    height.add_argument("--mask", help="height from mask alpha, or grey values for opaque masks")
    nm.add_argument("--strength", type=finite_number, default=4, help="slope multiplier (default 4)")
    nm.add_argument("--smooth", action="store_true", help="keep continuous normals instead of snapping directions")
    nm.set_defaults(fn=cmd_normalmap)

    lt = sub.add_parser("light", help="preview directional light on a sprite using a normal map")
    lt.add_argument("image")
    lt.add_argument("--normal", required=True, help="matching RGB(A) normal map")
    lt.add_argument("--direction", type=finite_number, nargs=3, metavar=("X", "Y", "Z"), default=(-1, 1, 1),
                    help="vector toward the light; axes are right, up, toward viewer")
    lt.add_argument("--palette", help="output palette (default sprite colours plus black)")
    lt.add_argument("-o", "--output")
    lt.set_defaults(fn=cmd_light)

    iso = sub.add_parser("iso", help="check 2:1 steps on a transparent diamond or isolated line")
    iso.add_argument("image")
    iso.add_argument("--mode", choices=["tile", "line"], default="tile")
    iso.add_argument("--footprint", help="expected occupied width and height, excluding transparent padding")
    iso.set_defaults(fn=cmd_iso)

    ft = sub.add_parser("font", help="export a BMFont descriptor or render text from bitmap glyphs")
    actions = ft.add_subparsers(dest="action", required=True)
    for action, description in [("export", "write glyph metrics and a BMFont .fnt file"),
                                ("render", "draw text from a glyph sheet or exported .fnt")]:
        fp = actions.add_parser(action, help=description)
        fp.add_argument("image", help="glyph sheet" if action == "export" else "glyph sheet or .fnt descriptor")
        fp.add_argument("--cell", required=action == "export", help="sheet cell size WxH")
        fp.add_argument("--chars", required=action == "export", help="characters assigned to cells in row-major order")
        fp.add_argument("--proportional", action="store_true", help="advance by ink width plus one pixel")
        fp.add_argument("-o", "--output")
        if action == "render":
            fp.add_argument("--text", required=True, help="text to render, including spaces or newlines")
        fp.set_defaults(fn=cmd_font)

    rt = sub.add_parser("route", help="model routing advice for a pixel-art task (benchmark rounds 2-3)")
    rt.add_argument("task", nargs="+")
    rt.add_argument("--quality", action="store_true", help="deliverable where quality matters more than time")
    rt.add_argument("--paid", choices=["fable", "astra"], help="user explicitly asked for a paid model")
    rt.set_defaults(fn=cmd_route)

    tl = sub.add_parser("tools", help="print the agent tool manifest (JSON)")
    tl.set_defaults(fn=cmd_tools)
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    try:
        a = ap.parse_args(argv)
        return a.fn(a)
    except (ValueError, KeyError, FileNotFoundError, OSError) as e:
        _emit({"error": f"{type(e).__name__}: {e}"})
        return 2
