"""Hard-gate validation ported from pixelart-bench/scorer.py, plus a fix list.

Gates: canvas size (native / clean integer upscale), colour count, minimum colours, palette membership,
transparency (border ring + no semi-transparent pixels) or full opacity, seamless x/y, sprite frame
count/consistency (coverage, distinct frames, silhouette IoU, palette overlap, bottom/centre drift),
icon coverage and single object, photo SSIM / luma correlation / colour fidelity.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from shlex import quote

from PIL import Image

from . import metrics as M
from .color import RGB, lab, parse_hex, to_hex
from .img import flat_data, alpha_stats, open_rgba, opaque_colors

THRESHOLDS = {
    "grid_nonuniform_max": 0.005,
    "palette_exact_min": 0.99,
    "palette_max_de": 5.0,
    "border_transparent_min": 0.6,
    "semi_transparent_max": 0,
    "min_colors": {"sprite": 2, "icon": 2, "items": 2, "tile": 2, "photo": 3, "any": 2},
    "sprite_coverage": [0.03, 0.90],
    "icon_coverage": [0.15, 0.95],
    "sprite_iou_mean_min": {"idle": 0.60, "walk": 0.45, "attack": 0.30},
    "sprite_center_drift_max": {"idle": 0.15, "walk": 0.25, "attack": 0.40},
    "sprite_palette_overlap_min": 0.5,
    "icon_main_component_min": 0.6,
    "icon_bg_share_max": 0.90,
    "seam_factor": 1.25,
    "seam_floor_de": 3.0,
    "photo_ssim_ref_factor": 0.5,
    "photo_luma_corr_min": 0.5,
    "photo_color_de_max": 20.0,
}
KINDS = ("any", "sprite", "icon", "items", "tile", "photo")


def bottom_drift_limit(h: int) -> int:
    return max(2, h // 8)


def distinct_frames_min(n: int) -> int:
    return max(2, math.ceil(n / 2))


@dataclass
class Spec:
    kind: str = "any"
    size: tuple[int, int] | None = None  # per frame
    frames: int = 1
    cols: int | None = None  # frames per row (default: all in one row)
    colors: int | None = None
    min_colors: int | None = None
    palette: list[str] | None = None  # hex strings
    palette_exact: bool = False
    transparent: str | None = None  # "require" | "forbid" | None
    seamless: str = ""  # "x", "y", "xy"
    anim: str = "walk"
    input: str | None = None  # photo source
    ssim_min: float | None = None
    related: list[str] = field(default_factory=list)
    color_check: bool = True
    allow_upscale: bool = False
    cvd: str | None = None
    cvd_threshold: float | None = None

    @classmethod
    def from_json(cls, path) -> "Spec":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError("spec must be a JSON object")
        if "size" in d and isinstance(d["size"], str):
            from .img import parse_size
            d["size"] = parse_size(d["size"])
        elif isinstance(d.get("size"), list):
            d["size"] = tuple(d["size"])
        if isinstance(d.get("transparent"), bool):
            d["transparent"] = "require" if d["transparent"] else "forbid"
        if isinstance(d.get("seamless"), list):
            if not all(isinstance(axis, str) for axis in d["seamless"]):
                raise ValueError("seamless needs axis names")
            d["seamless"] = "".join(d["seamless"])
        if isinstance(d.get("palette"), str):
            from .palettes import load
            d["palette"] = [to_hex(c) for c in load(d["palette"])]
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in d.items() if k in known})


def _check(name, value, threshold, ok, **extra) -> dict:
    c = {"name": name, "value": value, "threshold": threshold, "pass": bool(ok)}
    c.update(extra)
    return c


def _r(x, n=4):
    return None if x is None else round(float(x), n)


def palette_metrics(colors: dict[RGB, int], palette: list[RGB]) -> dict:
    total = sum(colors.values())
    if not total:
        return {"exact_frac": 0.0, "max_de": None, "off_palette": []}
    pal = set(palette)
    inside = sum(n for c, n in colors.items() if c in pal)
    off = [c for c in colors if c not in pal]
    worst = 0.0
    for c in off:
        worst = max(worst, min(math.dist(lab(c), lab(p)) for p in palette))
    return {"exact_frac": inside / total, "max_de": worst,
            "off_palette": [to_hex(c) for c in sorted(off, key=lambda c: -colors[c])[:12]]}


def split_frames(im: Image.Image, w: int, h: int, n: int, cols: int | None = None) -> list[Image.Image]:
    cols = cols or n
    return [im.crop(((i % cols) * w, (i // cols) * h, (i % cols + 1) * w, (i // cols + 1) * h)) for i in range(n)]


def sprite_metrics(frames: list[Image.Image]) -> dict:
    n = len(frames)
    masks = [M.alpha_mask(f) for f in frames]
    cover = [sum(map(sum, m)) / (len(m) * len(m[0])) for m in masks]
    ious = []
    for i in range(n):
        if n == 1 or (n == 2 and i == 1):
            continue
        ious.append(M.iou(masks[i], masks[(i + 1) % n]))
    sets = [set(opaque_colors(f)) for f in frames]
    overlaps = []
    for s in sets[1:]:
        m = min(len(s), len(sets[0]))
        overlaps.append(len(s & sets[0]) / m if m else 0.0)
    boxes = [M.bbox(m) for m in masks]
    if all(b is not None for b in boxes):
        cx = [(b[0] + b[2]) / 2 for b in boxes]
        bottoms = [b[3] for b in boxes]
        center_drift = max(abs(c - cx[0]) for c in cx)
        bottom_drift = max(abs(v - bottoms[0]) for v in bottoms)
    else:
        center_drift = bottom_drift = None
    if n > 1:
        # Ignore RGB hidden under zero alpha when comparing poses and loop changes.
        clear = Image.new("RGBA", frames[0].size)
        frames = [Image.alpha_composite(clear, f) for f in frames]
    distinct = len({f.tobytes() for f in frames})
    changes = [_frame_change(frames[i], frames[i + 1]) for i in range(n - 1)]
    loop = _frame_change(frames[-1], frames[0]) if n > 1 else 0.0
    med = M.percentile(changes, 50) if changes else 0.0
    return {
        "coverage": [_r(c) for c in cover],
        "iou_consecutive": [_r(v) for v in ious],
        "iou_mean": _r(M.mean(ious)) if ious else None,
        "palette_overlap_min": _r(min(overlaps)) if overlaps else 1.0,
        "bboxes": boxes,
        "center_drift_px": center_drift,
        "bottom_drift_px": bottom_drift,
        "distinct_frames": distinct,
        "loop_ratio": _r(loop / med) if med > 0 and loop > 0 else None,
    }


def _frame_change(a: Image.Image, b: Image.Image) -> float:
    pa, pb = list(flat_data(a)), list(flat_data(b))
    return sum(p != q for p, q in zip(pa, pb)) / max(1, len(pa))


def _grid(im: Image.Image, ew: int, eh: int) -> tuple[dict, Image.Image | None]:
    w, h = im.size
    tmax = THRESHOLDS["grid_nonuniform_max"]
    if (w, h) == (ew, eh):
        return {"status": "native", "scale": 1}, im
    if w % ew == 0 and h % eh == 0 and w // ew == h // eh and w // ew >= 2:
        k = w // ew
        frac = M.block_nonuniform(im, k)
        status = "clean_upscale" if frac <= tmax else "blurry_upscale"
        return {"status": status, "scale": k, "nonuniform_frac": _r(frac, 5)}, M.nearest_centre(im, k)
    info = {"status": "wrong_size", "scale": None}
    found = M.detect_integer_grid(im, 64, tmax)
    if found:
        info.update(detected_grid=found[0], detected_native_size=[w // found[0], h // found[0]])
    return info, None


def reference_ssim(src: Image.Image, w: int, h: int, colors: int | None, palette: list[RGB] | None) -> float:
    """SSIM of the naive baseline (BOX downscale + median cut / Lab-nearest palette), as in gen_cases.py."""
    small = src.convert("RGB").resize((w, h), Image.BOX)
    if palette:
        from .color import Matcher
        m = Matcher(palette, "lab")
        ref = Image.new("RGB", (w, h))
        ref.putdata([m.nearest(p) for p in flat_data(small)])
    else:
        ref = small.quantize(colors=colors or 32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGB")
    return M.photo_ssim(ref, src)


def validate(path, spec: Spec) -> dict:
    if type(spec.frames) is not int or spec.frames < 1 or (
        spec.cols is not None and (type(spec.cols) is not int or spec.cols < 1)
    ):
        raise ValueError("frames and cols must be positive integers")
    if spec.size is not None and (not isinstance(spec.size, (tuple, list)) or len(spec.size) != 2 or any(type(v) is not int or v < 1 for v in spec.size)):
        raise ValueError("size must have two positive integer dimensions")
    if not isinstance(spec.related, list) or any(not isinstance(p, str) for p in spec.related):
        raise ValueError("related must be a list of paths")
    if spec.related and spec.kind != "sprite":
        raise ValueError("related sheets require --kind sprite")
    if spec.colors is not None and (type(spec.colors) is not int or spec.colors < 1):
        raise ValueError("colors must be a positive integer")
    if spec.min_colors is not None and (type(spec.min_colors) is not int or spec.min_colors < 0):
        raise ValueError("min_colors must be a nonnegative integer")
    if spec.palette is not None and (not isinstance(spec.palette, list) or
                                     not spec.palette or any(not isinstance(c, str) for c in spec.palette)):
        raise ValueError("palette needs hex colours")
    if spec.ssim_min is not None and (type(spec.ssim_min) not in (float, int) or not -1 <= spec.ssim_min <= 1):
        raise ValueError("ssim_min must be between -1 and 1")
    if any(type(v) is not bool for v in (spec.palette_exact, spec.color_check, spec.allow_upscale)):
        raise ValueError("palette_exact, color_check and allow_upscale require booleans")
    if spec.input is not None and not isinstance(spec.input, str):
        raise ValueError("input must be a path string")
    if spec.cvd not in (None, "all", "protan", "deutan", "tritan"):
        raise ValueError("unknown CVD simulation")
    if spec.cvd_threshold is not None and (type(spec.cvd_threshold) not in (int, float)
            or not math.isfinite(spec.cvd_threshold) or spec.cvd_threshold < 0):
        raise ValueError("CVD threshold must be finite and nonnegative")
    if spec.kind not in KINDS or spec.transparent not in (None, "require", "forbid"):
        raise ValueError("unknown asset kind or transparency setting")
    if spec.seamless not in ("", "x", "y", "xy", "yx") or spec.anim not in ("idle", "walk", "attack"):
        raise ValueError("unknown seamless axis or animation type")
    res: dict = {"file": str(path), "spec": {k: v for k, v in asdict(spec).items() if v not in (None, "", False)},
                 "checks": [], "metrics": {}}
    checks, m = res["checks"], res["metrics"]
    p = Path(path)
    if not p.is_file():
        checks.append(_check("present", False, True, False))
        return _finish(res, spec)
    try:
        im = open_rgba(p)
    except Exception as e:  # noqa: BLE001 - any decode failure is a gate failure
        checks.append(_check("decodable", f"{type(e).__name__}: {e}", True, False))
        return _finish(res, spec)
    res["size"] = list(im.size)
    n = max(1, spec.frames)
    cols = spec.cols or n
    rows = math.ceil(n / cols)
    if spec.size:
        fw, fh = spec.size
        ew, eh = fw * cols, fh * rows
        grid, native = _grid(im, ew, eh)
        res["grid"] = grid
        st = grid["status"]
        ok = st == "native" or (spec.allow_upscale and st == "clean_upscale")
        checks.append(_check("canvas_size", st, f"{ew}x{eh}", ok, lenient=st in ("native", "clean_upscale")))
    else:
        native = im
        fw, fh = im.width // cols, im.height // rows
        if im.width % cols or im.height % rows or min(fw, fh) < 1:
            checks.append(_check("frame_grid", list(im.size), [cols, rows], False))
        found = M.detect_integer_grid(im, 64, THRESHOLDS["grid_nonuniform_max"]) if len(opaque_colors(im)) > 1 else None
        res["grid"] = {"status": "unspecified", "detected_grid": found[0] if found else 1}
        if found:
            checks.append(_check("native_resolution", f"{found[0]}x upscale", "1x", False))
    if native is None:
        native = im
    a = alpha_stats(native)
    cols_used = opaque_colors(native)
    m["distinct_colors"] = len(cols_used)
    m["semi_transparent_px"] = a["semi"]
    m["transparent_frac"] = _r(a["transparent"] / a["total"])
    pal = [parse_hex(c) for c in spec.palette] if spec.palette else None
    if spec.cvd:
        from .cvd import MATRICES, report
        from .img import visible_colors
        colors = pal or visible_colors(native)
        modes = MATRICES if spec.cvd == "all" else [spec.cvd]
        threshold = 5.0 if spec.cvd_threshold is None else spec.cvd_threshold
        m["cvd"] = {mode: report(colors, mode, threshold) for mode in modes}
        count = sum(len(r["collisions"]) for r in m["cvd"].values())
        checks.append(_check("cvd", count, 0, count == 0))
    limit = spec.colors or (len(pal) if pal else None)
    if limit:
        checks.append(_check("color_limit", len(cols_used), limit, len(cols_used) <= limit))
    mincol = spec.min_colors if spec.min_colors is not None else THRESHOLDS["min_colors"].get(spec.kind, 2)
    checks.append(_check("min_colors", len(cols_used), mincol, len(cols_used) >= mincol))
    if pal:
        pm = palette_metrics(cols_used, pal)
        m["palette_exact_frac"] = _r(pm["exact_frac"])
        m["palette_max_de"] = _r(pm["max_de"], 2)
        m["off_palette_colors"] = pm["off_palette"]
        if spec.palette_exact:
            checks.append(_check("in_palette", m["palette_exact_frac"], 1.0, pm["exact_frac"] == 1.0))
        else:
            ok = pm["exact_frac"] >= THRESHOLDS["palette_exact_min"] and pm["max_de"] is not None and pm["max_de"] <= THRESHOLDS["palette_max_de"]
            checks.append(_check("palette_adherence", [m["palette_exact_frac"], m["palette_max_de"]],
                                 [THRESHOLDS["palette_exact_min"], THRESHOLDS["palette_max_de"]], ok))
    shape_ok = native.size == (fw * cols, fh * rows)
    frames = split_frames(native, fw, fh, n, cols) if shape_ok else [native]
    if spec.transparent == "require":
        ring = [v for f in frames for v in M.border_ring_alpha(f)]
        btf = sum(v == 0 for v in ring) / len(ring)
        m["border_transparent_frac"] = _r(btf)
        checks.append(_check("bg_transparent", _r(btf), THRESHOLDS["border_transparent_min"], btf >= THRESHOLDS["border_transparent_min"]))
        checks.append(_check("no_semi_transparent", a["semi"], 0, a["semi"] == 0))
    elif spec.transparent == "forbid":
        nn = a["total"] - a["opaque"]
        checks.append(_check("fully_opaque", nn, 0, nn == 0))
    elif a["semi"]:
        checks.append(_check("no_semi_transparent", a["semi"], 0, False))
    if not shape_ok:
        return _finish(res, spec)
    if spec.seamless:
        for ax in spec.seamless:
            sm = M.seam_metrics(native, ax, THRESHOLDS["seam_factor"], THRESHOLDS["seam_floor_de"])
            m[f"seam_{ax}"] = sm
            checks.append(_check(f"seamless_{ax}", sm["seam_de"], sm["limit_de"], sm["pass"]))
    if spec.kind == "sprite" or (spec.kind == "any" and n > 1 and spec.transparent == "require"):
        _sprite_checks(frames, fw, fh, spec, checks, m)
        if spec.related:
            _cross_animation(frames[0], spec.related, checks)
    elif spec.kind in ("icon", "items"):
        _icon_checks(frames, spec, checks, m)
    elif spec.kind == "photo":
        _photo_checks(native, spec, pal, checks, m)
    return _finish(res, spec)


def _cross_animation(first, related, checks):
    mask, palette = M.alpha_mask(first), set(opaque_colors(first))
    overlaps, ious = [], []
    for path in related:
        sheet = open_rgba(path)
        if sheet.width % first.width or sheet.height % first.height:
            checks.append(_check("related_grid", path, list(first.size), False))
            continue
        cell = sheet.crop((0, 0, first.width, first.height))
        ious.append(M.iou(mask, M.alpha_mask(cell)))
        other = set(opaque_colors(cell))
        size = min(len(palette), len(other))
        overlaps.append(len(palette & other) / size if size else 0)
    if ious:
        checks.append(_check("cross_anim_iou", _r(min(ious)), 0.30, min(ious) >= 0.30))
        checks.append(_check("cross_anim_palette_overlap", _r(min(overlaps)), 0.5, min(overlaps) >= 0.5))


def _sprite_checks(frames, w, h, spec, checks, m):
    n = len(frames)
    sm = sprite_metrics(frames)
    m["sprite"] = sm
    anim = spec.anim if spec.anim in THRESHOLDS["sprite_iou_mean_min"] else "walk"
    cmin, cmax = THRESHOLDS["sprite_coverage"]
    checks.append(_check("frames_nonempty", [min(sm["coverage"]), max(sm["coverage"])], [cmin, cmax],
                         min(sm["coverage"]) >= cmin and max(sm["coverage"]) <= cmax))
    if n < 2:
        return
    dmin = distinct_frames_min(n)
    checks.append(_check("animated", sm["distinct_frames"], dmin, sm["distinct_frames"] >= dmin))
    t = THRESHOLDS["sprite_iou_mean_min"][anim]
    checks.append(_check("silhouette_iou", sm["iou_mean"], t, sm["iou_mean"] is not None and sm["iou_mean"] >= t))
    t = THRESHOLDS["sprite_palette_overlap_min"]
    checks.append(_check("frame_palette_overlap", sm["palette_overlap_min"], t, sm["palette_overlap_min"] >= t))
    tb = bottom_drift_limit(h)
    tc = THRESHOLDS["sprite_center_drift_max"][anim] * w
    bd, cd = sm["bottom_drift_px"], sm["center_drift_px"]
    checks.append(_check("bbox_bottom_drift", bd, tb, bd is not None and bd <= tb))
    checks.append(_check("bbox_center_drift", cd, _r(tc, 2), cd is not None and cd <= tc))


def _icon_checks(frames, spec, checks, m):
    covs, shares = [], []
    for f in frames:
        if spec.transparent == "require":
            mask = M.alpha_mask(f)
            covs.append(sum(map(sum, mask)) / (f.width * f.height))
            shares.append(M.largest_component_share(mask))
    if covs:
        cmin, cmax = THRESHOLDS["icon_coverage"]
        m["coverage"] = [_r(c) for c in covs]
        m["main_component_share"] = [_r(s) for s in shares]
        checks.append(_check("coverage", m["coverage"], [cmin, cmax], all(cmin <= c <= cmax for c in covs)))
        t = THRESHOLDS["icon_main_component_min"]
        checks.append(_check("single_object", m["main_component_share"], t, all(s >= t for s in shares)))
        if len(frames) > 1:
            hs = [(b[3] - b[1] + 1) if b else 0 for b in (M.bbox(M.alpha_mask(f)) for f in frames)]
            m["bbox_heights"] = hs
            m["height_similarity"] = _r(min(hs) / max(hs)) if max(hs) else 0.0
    else:
        for f in frames:
            cnt = f.convert("RGB").getcolors(maxcolors=f.width * f.height)
            share = max(n for n, _ in cnt) / (f.width * f.height)
            covs.append(share)
        m["dominant_color_share"] = [_r(s) for s in covs]
        t = THRESHOLDS["icon_bg_share_max"]
        checks.append(_check("has_object", m["dominant_color_share"], t, all(s <= t for s in covs)))


def _photo_checks(native, spec, pal, checks, m):
    if not spec.input:
        return
    src = open_rgba(spec.input).convert("RGB")
    rgb = native.convert("RGB")
    s = M.photo_ssim(rgb, src)
    m["ssim"] = _r(s)
    t = spec.ssim_min
    if t is None:
        ref = reference_ssim(src, native.width, native.height, spec.colors, pal)
        m["ssim_reference"] = _r(ref)
        t = THRESHOLDS["photo_ssim_ref_factor"] * ref
    checks.append(_check("ssim", _r(s), _r(t), s >= t))
    r = M.photo_luma_corr(rgb, src)
    m["luma_corr"] = _r(r)
    checks.append(_check("luma_correlation", _r(r), THRESHOLDS["photo_luma_corr_min"], r >= THRESHOLDS["photo_luma_corr_min"]))
    if spec.color_check:
        de = M.photo_color_de(rgb, src)
        m["color_de_8x8"] = _r(de, 2)
        checks.append(_check("color_fidelity", _r(de, 2), THRESHOLDS["photo_color_de_max"], de <= THRESHOLDS["photo_color_de_max"]))


# ----------------------------------------------------------------------------- fixes

def _finish(res: dict, spec: Spec) -> dict:
    res["pass"] = all(c["pass"] for c in res["checks"])
    res["pass_lenient"] = all(c.get("lenient", c["pass"]) for c in res["checks"])
    res["failed"] = [c["name"] for c in res["checks"] if not c["pass"]]
    res["fixes"] = fixes(res, spec)
    return res


def fixes(res: dict, spec: Spec) -> list[dict]:
    f = quote(res["file"])
    out = []
    grid = res.get("grid", {})
    m = res.get("metrics", {})

    def add(check, problem, fix, cmd=None):
        out.append({"check": check, "problem": problem, "fix": fix, **({"command": cmd} if cmd else {})})

    for c in res["checks"]:
        if c["pass"]:
            continue
        n = c["name"]
        if n in ("present", "decodable"):
            add(n, "file missing or unreadable", "Save a valid PNG at the expected path.")
        elif n == "related_grid":
            add(n, "related sheet has partial cells", "Supply a related animation at the same native frame size.")
        elif n.startswith("cross_anim_"):
            add(n, "first poses differ across animations", "Use a common character silhouette, palette and anchor.")
        elif n == "frame_grid":
            add(n, "partial frame cells", "Use a sheet divisible into the requested columns and rows.")
        elif n == "canvas_size":
            st = grid.get("status")
            if st == "clean_upscale":
                add(n, f"clean {grid['scale']}x upscale", f"Save at native size; downscale by {grid['scale']}.",
                    f"lnpx downscale {f} --factor {grid['scale']} --method center -o {f}")
            elif st == "blurry_upscale":
                add(n, f"{grid['scale']}x upscale with off-grid (smoothed) pixels", "Snap back to the native grid, then re-quantize.",
                    f"lnpx downscale {f} --size {c['threshold']} --method kcentroid -o {f}")
            else:
                g = grid.get("detected_grid")
                extra = f" (detected a uniform {g}x grid -> {grid.get('detected_native_size')})" if g else ""
                add(n, f"size {res.get('size')} is not {c['threshold']}{extra}",
                    "Redraw on the exact canvas, or snap a fake-pixel image to its grid and resize.",
                    f"lnpx grid {f}" if not g else f"lnpx downscale {f} --factor {g} --method center -o {f}")
        elif n == "native_resolution":
            add(n, f"image is a {res['grid']['detected_grid']}x nearest upscale", "Keep the working file at native resolution; upscale only previews.",
                f"lnpx downscale {f} --factor {res['grid']['detected_grid']} --method center -o {f}")
        elif n == "cvd":
            add(n, "palette colours converge under simulated colour vision",
                "Increase the lightness or hue separation of the pairs listed in metrics.cvd.")
        elif n == "color_limit":
            add(n, f"{c['value']} colours > {c['threshold']}", "Reduce to the limit with a shared palette (no new colours afterwards).",
                f"lnpx quantize {f} --colors {c['threshold']} -o {f}")
        elif n == "min_colors":
            add(n, f"only {c['value']} colour(s)", "Output is empty or flat; draw the subject with at least a light, mid and dark tone.")
        elif n in ("palette_adherence", "in_palette"):
            offs = ", ".join(m.get("off_palette_colors", [])[:6])
            add(n, f"off-palette colours: {offs}", "Snap every opaque pixel to the given palette.",
                f"lnpx quantize {f} --palette {_pal_arg(spec)} -o {f}")
        elif n == "bg_transparent":
            add(n, f"border transparent share {c['value']} < {c['threshold']}", "Background must be alpha 0; remove the flat background.",
                f"lnpx bg remove {f} -o {f}")
        elif n == "no_semi_transparent":
            add(n, f"{c['value']} semi-transparent pixels", "Binarize alpha (pixel art has no soft edges).",
                f"lnpx bg binarize {f} -o {f}")
        elif n == "fully_opaque":
            add(n, f"{c['value']} non-opaque pixels", "Fill the background with an opaque palette colour.",
                f"lnpx bg fill {f} --color '#000000' -o {f}")
        elif n.startswith("seamless_"):
            ax = n[-1]
            add(n, f"wrap seam dE {c['value']} > {c['threshold']} on {ax}", "Offset the tile by half, repaint the now-central seam, offset back.",
                f"lnpx tile offset {f} -o {f}.offset.png && lnpx tile preview {f} -o {f}.3x3.png")
        elif n == "frames_nonempty":
            add(n, f"frame coverage {c['value']} outside {c['threshold']}", "Every frame needs the subject, not filling the whole cell.")
        elif n == "animated":
            add(n, f"only {c['value']} distinct frames", "Frames are copies; draw real in-between poses (contact, passing, up, down).")
        elif n == "silhouette_iou":
            add(n, f"consecutive-frame silhouette IoU {c['value']} < {c['threshold']}", "The character changes shape too much between frames; keep the torso/head fixed and move limbs.")
        elif n == "frame_palette_overlap":
            add(n, f"frames share too few colours ({c['value']})", "Quantize the whole sheet at once so every frame uses one palette.",
                f"lnpx quantize {f} --colors {spec.colors or 16} -o {f}")
        elif n in ("bbox_bottom_drift", "bbox_center_drift"):
            add(n, f"{n.split('_')[1]} drift {c['value']}px > {c['threshold']}px", "Pin the feet to one ground line and centre each frame.",
                f"lnpx sheet align {f} --frame {spec.size[0]}x{spec.size[1]} --anchor bottom -o {f}" if spec.size else None)
        elif n == "coverage":
            add(n, f"object coverage {c['value']} outside {c['threshold']}", "Scale the object to fill roughly 30-75% of the cell with a transparent margin.")
        elif n == "single_object":
            add(n, f"largest connected part {c['value']} < {c['threshold']}", "Join floating bits into one silhouette; delete stray pixels.",
                f"lnpx cleanup {f} --fix -o {f}")
        elif n == "has_object":
            add(n, f"one colour fills {c['value']} of the canvas", "Draw an object on the background.")
        elif n in ("ssim", "luma_correlation", "color_fidelity"):
            size = f"{spec.size[0]}x{spec.size[1]}" if spec.size else "WxH"
            pal = f" --palette {_pal_arg(spec)}" if spec.palette else f" --colors {spec.colors or 32}"
            add(n, f"{n} {c['value']} vs {c['threshold']}", "Conversion lost the source's structure or colours; reconvert from the source and redraw on top.",
                f"lnpx downscale {quote(spec.input or 'SOURCE')} --size {size} --method kcentroid{pal} -o {f}")
    return out


def _pal_arg(spec: Spec) -> str:
    return "'" + ",".join(spec.palette or []) + "'"
