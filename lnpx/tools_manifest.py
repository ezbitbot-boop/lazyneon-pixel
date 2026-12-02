"""Agent-facing tool manifest: one entry per `lnpx` subcommand (name, purpose, command template)."""
from __future__ import annotations

TOOLS = [
    ("pixel_validate", "Hard gates (size, colours, palette, transparency, seams, sprite consistency, photo SSIM) + fix list. Exit 1 on failure.",
     "lnpx validate IMAGE [--spec spec.json] [--kind sprite|icon|items|tile|photo] [--size WxH] [--frames N] [--colors N] [--palette P] [--transparent require|forbid] [--seamless x|y|xy] [--input SRC] [--style] [--cvd [MODE]] [--cvd-threshold DE]"),
    ("pixel_quantize", "Reduce to N colours (k-means Oklab, median cut, octree) or snap to a palette, optional dithering.",
     "lnpx quantize IMAGE (--colors N | --palette P) [--method kmeans|mediancut|octree] [--dither none|bayer4|floyd-steinberg|...] -o OUT"),
    ("pixel_dither", "Dither onto a palette: bayer2/4/8, floyd-steinberg, atkinson, sierra-lite, jjn.",
     "lnpx dither IMAGE --palette P --algo bayer4 [--strength 0.5] -o OUT"),
    ("pixel_palette", "Exchange, extract or apply a palette, generate and inspect hue-shifted ramps.",
     "lnpx palette list|show|extract|apply|ramp|lint [TARGET] [--palette P] [--steps N] [-o OUT]"),
    ("pixel_downscale", "Photo or fake pixel art -> true pixel grid with edge-preserving sampling (kcentroid/mode), optional palette.",
     "lnpx downscale IMAGE (--size WxH | --factor K | --auto) [--method kcentroid|mode|median|box|center] [--colors N | --palette P] -o OUT"),
    ("pixel_degrid", "Restore an estimated native grid with optional palette snapping.", "lnpx degrid IMAGE [--palette P] -o OUT"),
    ("pixel_contrast", "Check opaque sRGB colour pairs against a minimum ratio.", "lnpx contrast FG BG [--minimum 4.5]"),
    ("pixel_preview", "Render an animated preview or labelled contact sheet.", "lnpx preview IMAGE... [--frame WxH] --format gif|apng|contact -o OUT"),
    ("pixel_tools", "Enumerate available commands.", "lnpx tools"),
    ("pixel_grid", "Detect the pixel grid (cell size, offset, native size) of an upscaled or AI-generated image.",
     "lnpx grid IMAGE"),
    ("pixel_cleanup", "Find specks/orphans, L-shaped doubles, jaggies, near-duplicate colours; --fix repairs the safe ones.",
     "lnpx cleanup IMAGE [--fix -o OUT] [--merge-de 3]"),
    ("pixel_upscale", "Integer upscale for export: nearest, scale2x (EPX), scale3x, scale4x.",
     "lnpx upscale IMAGE --method nearest|scale2x|scale3x|scale4x [--scale K] -o OUT"),
    ("pixel_rotate", "Rotate without new colours (RotSprite-style 8x Scale2x sampling, or nearest).",
     "lnpx rotate IMAGE --angle DEG [--method rotsprite|nearest] -o OUT"),
    ("pixel_sheet", "Sprite sheets: split, join, align (fix bottom/centre drift), animated preview (GIF/APNG/WebP, labelled), filmstrip with onion skin.",
     "lnpx sheet split|join|align|preview|strip|export|validate INPUT... [--frame WxH] [--scale 4] [--fps 8] -o OUT"),
    ("pixel_contact", "Contact sheet of many images with readable labels and optional PASS/FAIL from a spec.",
     "lnpx contact IMAGES... -o OUT.png [--validate spec.json]"),
    ("pixel_tile", "Tiles: seam check (dE vs interior), 3x3 wrap preview, half offset for repainting seams.",
     "lnpx tile check|preview|offset|template IMAGE [--axes xy] [-o OUT]"),
    ("pixel_bg", "Remove a flat background (border flood fill), binarize alpha, or fill transparency.",
     "lnpx bg remove|binarize|fill IMAGE [--color #hex] [--tolerance 10] -o OUT"),
    ("pixel_outline", "Draw a one-pixel solid or selective silhouette outline.",
     "lnpx outline IMAGE [--position inner|outer] [--color HEX | --selout] [--palette P] [--diagonal] -o OUT"),
    ("pixel_cvd", "Simulate colour vision and report low-separation palette pairs.",
     "lnpx cvd [IMAGE] [--palette P] [--mode protan|deutan|tritan] [--threshold DE] [-o OUT]"),
    ("pixel_route", "Model routing advice for a pixel-art task from the benchmark (never launches a model).",
     "lnpx route TASK TEXT [--quality] [--paid fable|astra]"),
]


def manifest() -> dict:
    return {"runner": "python3 <plugin>/bin/lnpx  (or: python3 -m lnpx from the plugin root)",
            "output": "one JSON object on stdout; exit 0 ok, 1 validation failed, 2 usage/input error",
            "tools": [{"name": n, "description": d, "command": c} for n, d, c in TOOLS]}
