from cli_case import CliCase
from PIL import Image

from lnpx.img import open_rgba, pixels


class PixelFidelityTests(CliCase):
    def test_degrid_recovers_scaled_horizontal_and_vertical_strips(self):
        for size in ((5, 1), (1, 5)):
            with self.subTest(size=size):
                strip = Image.new("RGBA", size)
                strip.putdata([(i * 50, 20, 30, 255) for i in range(5)])
                large = self.cli("upscale", self.put(strip), "--scale", 4)["output"]
                grid = self.cli("grid", large)
                self.assertEqual(grid["integer_upscale"], 4)
                self.assertEqual(grid["detected"]["native_size"], list(size))
                restored = self.result_image("degrid", large)
                self.assertEqual(restored.size, size)
                self.assertEqual(restored.tobytes(), strip.tobytes())

    def test_quarter_turn_without_expansion_keeps_rows_intact(self):
        im = Image.new("RGBA", (4, 3))
        im.putdata([(i, 0, 0, 255) for i in range(1, 13)])
        source = self.put(im)
        for angle, expected in [(90, [4, 8, 12, 0, 3, 7, 11, 0, 2, 6, 10, 0]),
                                (-90, [0, 10, 6, 2, 0, 11, 7, 3, 0, 12, 8, 4])]:
            for method in ("nearest", "rotsprite"):
                with self.subTest(angle=angle, method=method):
                    out = self.result_image("rotate", source, "--angle", angle, "--method", method, "--no-expand")
                    self.assertEqual(out.size, im.size)
                    self.assertEqual(pixels(out), [(i, 0, 0, 255 if i else 0) for i in expected])

    def test_octree_keeps_distinct_shades_within_budget(self):
        im = Image.new("RGBA", (3, 1))
        im.putdata([(96, 96, 96, 255), (111, 111, 111, 255), (255, 0, 0, 0)])
        source = self.put(im)
        options = ("--method", "octree", "--colors", 2)
        expected = ["#606060", "#6f6f6f"]
        self.assertCountEqual(self.cli("palette", "extract", source, *options)["colors"], expected)
        result = self.cli("quantize", source, *options)
        self.assertCountEqual(result["palette"], expected)
        self.assertEqual(pixels(open_rgba(result["output"])), pixels(im)[:2] + [(0, 0, 0, 0)])

    def test_cleanup_does_not_chain_merges_beyond_threshold(self):
        # Adjacent greys are about 2.4 apart in CIE76, but the endpoints are 4.9 apart.
        dark, mid, light = [(v, v, v, 255) for v in (100, 106, 112)]
        im = Image.new("RGBA", (9, 1))
        im.putdata([dark] * 4 + [mid] * 3 + [light] * 2)
        result = self.cli("cleanup", self.put(im), "--fix", "--merge-de", 3)
        self.assertEqual(result["fixed"]["merged"], 1)
        self.assertEqual(pixels(open_rgba(result["output"])), [dark] * 7 + [light] * 2)
