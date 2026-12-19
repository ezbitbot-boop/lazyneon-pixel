from PIL import Image

from cli_case import CliCase
from fixtures import CLEAR, fake_pixel_art, gradient_tile, icon, photo
from lnpx.color import parse_hex
from lnpx.img import open_rgba, opaque_colors


class ColorTests(CliCase):
    def test_bundled_palette_roundtrips(self):
        names = {p["name"] for p in self.cli("palette", "list")["palettes"]}
        self.assertIn("gameboy", names)
        self.assertNotIn("db16", names)
        for suffix in ("gpl", "pal", "hex", "txt", "json"):
            path = self.root / ("sample." + suffix)
            original = self.cli("palette", "show", "gameboy", "-o", path)["colors"]
            self.assertEqual(self.cli("palette", "show", path)["colors"], original)

    def test_ramp_rotates_hue_and_preserves_base(self):
        p = self.root / "ramp.hex"
        result = self.cli("palette", "ramp", "#997348", "--steps", 5, "-o", p)
        self.assertEqual(result["colors"][2], "#997348")
        self.assertTrue(result["increasing_lightness"])
        self.assertEqual(result["chroma_peak_index"], 2)
        for delta in result["hue_steps"]:
            self.assertAlmostEqual(delta, 20, delta=3)
        self.assertEqual(self.cli("palette", "lint", p)["colors"], result["colors"])

    def test_extract_then_apply(self):
        path = self.put(icon())
        pal = self.root / "extract.json"
        result = self.cli("palette", "extract", path, "--colors", 3, "-o", pal)
        out = self.result_image("palette", "apply", path, "--palette", pal)
        self.assertEqual(out.getchannel("A").tobytes(), icon().getchannel("A").tobytes())
        self.assertLessEqual(set(opaque_colors(out)), set(map(parse_hex, result["colors"])))

    def test_quantizers_fit_budget_and_ignore_hidden_rgb(self):
        im = photo(20, 20).convert("RGBA")
        for method in ("mediancut", "octree", "kmeans"):
            path = self.put(im)
            result = self.cli("quantize", path, "--colors", 4, "--method", method)
            self.assertLessEqual(result["colors_used"], 4)
            self.assertGreater(result["colors_used"], 1)
            hidden = Image.new("RGBA", (8, 8), (255, 0, 0, 0))
            hidden.putpixel((1, 1), (0, 255, 0, 255))
            self.assertEqual(self.cli("quantize", self.put(hidden), "--colors", 2, "--method", method)["palette"],
                             ["#00ff00"])

    def test_empty_quantization(self):
        out = self.result_image("quantize", self.put(Image.new("RGBA", (8, 8))), "--colors", 4)
        self.assertIsNone(out.getbbox())

    def test_dither_patterns_and_transparency(self):
        im = Image.new("RGBA", (16, 16), (128, 128, 128, 255))
        im.putpixel((0, 0), CLEAR)
        path = self.put(im)
        gradient = self.put(gradient_tile(16, 16), "gradient.png")
        patterns = []
        for algo in ("none", "bayer", "floyd", "atkinson", "sierra-lite", "jjn"):
            out = self.result_image("dither", path, "--palette", "1bit", "--algo", algo)
            self.assertEqual(out.getpixel((0, 0)), CLEAR)
            colors = set(opaque_colors(out))
            self.assertLessEqual(colors, {(0, 0, 0), (255, 255, 255)})
            self.assertEqual(len(colors), 1 if algo == "none" else 2)
            shaded = self.result_image("dither", gradient, "--palette", "1bit", "--algo", algo)
            patterns.append((out.tobytes(), shaded.tobytes()))
        self.assertEqual(len(set(patterns)), len(patterns))

    def test_contrast_pairs_and_threshold_precision(self):
        self.assertEqual(self.cli("contrast", "#000", "#fff", "--minimum", 21)["pairs"][0]["ratio"], 21)
        self.assertFalse(self.cli("contrast", "#777", "#fff", status=1)["pass"])
        self.assertEqual(len(self.cli("contrast", "--palette", "gray-4", status=1)["pairs"]), 6)


class ImageTests(CliCase):
    def test_degrid_recovers_native_pixels(self):
        art = icon(16, 16)
        path = self.put(fake_pixel_art(art, 4))
        self.assertEqual(self.cli("grid", path)["integer_upscale"], 4)
        self.assertEqual(self.result_image("degrid", path).tobytes(), art.tobytes())

    def test_degrid_fractional_blurred_offset(self):
        art = icon(16, 16)
        path = self.put(fake_pixel_art(art, 3.5, 1.5, blur=True))
        result = self.cli("degrid", path, "--palette", "1bit")
        self.assertEqual(result["size"], [16, 16])
        for cell in result["grid"]["cell"]:
            self.assertAlmostEqual(cell, 3.5, delta=.1)
        restored = open_rgba(result["output"])
        self.assertEqual(restored.getchannel("A").tobytes(), art.getchannel("A").tobytes())

    def test_flat_degrid_retains_dimensions(self):
        self.assertEqual(self.result_image("degrid", self.put(Image.new("RGB", (10, 12)))).size, (10, 12))

    def test_edge_preserving_downscale(self):
        src = gradient_tile()
        out = self.result_image("downscale", self.put(src), "--size", "8x8")
        self.assertEqual(out.size, (8, 8))
        self.assertLessEqual(set(opaque_colors(out)), set(opaque_colors(src)))
        self.assertGreater(len(opaque_colors(out)), 4)

    def test_cleanup_coordinates_overlay_and_fix(self):
        im = Image.new("RGBA", (12, 12))
        for pt in [(2, 2), (6, 6), (6, 7), (7, 7)]:
            im.putpixel(pt, (10, 20, 30, 255))
        path = self.put(im)
        overlay = self.root / "mark.png"
        result = self.cli("cleanup", path, "--fix", "--overlay", overlay)
        self.assertIn([2, 2], result["orphan_positions"])
        self.assertIn([6, 7], result["doubles"])
        self.assertEqual(open_rgba(overlay).getpixel((2, 2)), (255, 0, 0, 255))
        self.assertEqual(open_rgba(result["output"]).getpixel((2, 2)), CLEAR)
        self.assertEqual(open_rgba(path).tobytes(), im.tobytes())

    def test_jagged_line_report(self):
        im = Image.new("RGBA", (18, 8))
        x = 0
        for y, run in enumerate([3, 3, 1, 3, 3]):
            for _ in range(run):
                im.putpixel((x, y), (255, 255, 255, 255))
                x += 1
        self.assertIn([6, 2], [j["at"] for j in self.cli("cleanup", self.put(im))["jaggies"]])

    def test_epx_corner_and_nearest(self):
        im = Image.new("RGB", (3, 3), "white")
        for pt in [(0, 1), (1, 0)]:
            im.putpixel(pt, (0, 0, 0))
        path = self.put(im)
        for method, expected in [("epx", 0), ("nearest", 255)]:
            out = self.result_image("upscale", path, "--method", method)
            self.assertEqual(out.size, (6, 6))
            self.assertEqual(out.getpixel((2, 2))[0], expected)

    def test_rotsprite_stays_on_palette(self):
        im = icon(16, 16)
        out = self.result_image("rotate", self.put(im), "--angle", 37)
        self.assertGreater(out.width, im.width)
        self.assertLessEqual(set(opaque_colors(out)), set(opaque_colors(im)))

    def test_bg_flood_preserves_enclosed_pixel(self):
        im = Image.new("RGB", (5, 5), "blue")
        im.paste("white", (1, 1, 4, 4))
        im.putpixel((2, 2), (0, 0, 255))
        path = self.put(im)
        out = self.result_image("bg", "remove", path)
        self.assertEqual(out.getpixel((0, 0)), CLEAR)
        self.assertEqual(out.getpixel((2, 2)), (0, 0, 255, 255))
        self.assertEqual(self.result_image("bg", "fill", self.put(out), "--color", "#123456").getpixel((0, 0)),
                         (18, 52, 86, 255))

    def test_bg_remove_counts_each_border_pixel_once(self):
        for w, h in [(4, 3), (5, 1), (1, 5)]:
            with self.subTest(size=(w, h)):
                im = Image.new("RGB", (w, h), "white")
                corners = {(x, y) for x in (0, w - 1) for y in (0, h - 1)}
                for point in corners:
                    im.putpixel(point, (0, 0, 0))
                result = self.cli("bg", "remove", self.put(im))
                self.assertEqual(result["color"], "#ffffff")
                self.assertEqual(result["removed"], w * h - len(corners))
                out = open_rgba(result["output"])
                for point in corners:
                    self.assertEqual(out.getpixel(point), (0, 0, 0, 255))

    def test_bg_fill_respects_alpha_threshold(self):
        im = Image.new("RGBA", (2, 1), (255, 0, 0, 199))
        im.putpixel((1, 0), (255, 0, 0, 200))
        out = self.result_image("bg", "fill", self.put(im), "--color", "#0000ff", "--alpha-threshold", 200)
        self.assertEqual(out.getpixel((0, 0)), (0, 0, 255, 255))
        self.assertEqual(out.getpixel((1, 0)), (255, 0, 0, 255))

    def test_lint_locates_palette_alpha_and_detached_regions(self):
        im = Image.new("RGBA", (10, 7))
        im.paste("white", (0, 0, 3, 3))
        im.paste("red", (6, 2, 8, 4))
        im.putpixel((8, 2), (255, 255, 255, 160))
        report = self.cli("cleanup", self.put(im), "--palette", "1bit", "--overlay", self.root / "marked.png")
        self.assertEqual(report["detached_components"][0]["bbox"], [6, 2, 8, 3])
        self.assertEqual(len(report["off_palette_positions"]), 4)
        self.assertEqual(report["semi_transparent_positions"], [[8, 2]])
        overlay = open_rgba(report["overlay"])
        self.assertEqual(overlay.getpixel((6, 2)), (0, 0, 255, 255))
        self.assertEqual(overlay.getpixel((8, 2)), (255, 165, 0, 255))
