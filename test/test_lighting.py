import math

from PIL import Image

from cli_case import CliCase
from lnpx.img import flat_data


class LightingTests(CliCase):
    def test_flat_and_transparent_pixels(self):
        im = Image.new("RGBA", (4, 4), (60, 60, 60, 170))
        im.putpixel((0, 0), (200, 0, 50, 0))
        out = self.result_image("normalmap", self.put(im))
        self.assertEqual(out.getpixel((2, 2)), (128, 128, 255, 170))
        self.assertEqual(out.getpixel((0, 0)), (128, 128, 255, 0))

    def test_sobel_plane_from_external_height(self):
        base = self.put(Image.new("RGB", (3, 3), "white"))
        height = Image.new("L", (3, 3))
        height.putdata([x * 40 + y * 20 for y in range(3) for x in range(3)])
        args = ("normalmap", base, "--height", self.put(height, "height.png"), "--strength", "4")
        out = self.result_image(*args, "--smooth")
        vector = (-160/255, 80/255, 1)
        target = [round(128 + 127 * v / math.hypot(*vector)) for v in vector]
        self.assertEqual(list(out.getpixel((1, 1))[:3]), target)
        self.assertNotEqual(self.result_image(*args).getpixel((1, 1)), out.getpixel((1, 1)))

    def test_alpha_mask_and_quantized_direction_count(self):
        base = self.put(Image.new("RGB", (15, 15), "white"))
        mask = Image.new("RGBA", (15, 15))
        mask.putdata([(0, 0, 0, (x*x + 2*y*y) % 256) for y in range(15) for x in range(15)])
        out = self.result_image("normalmap", base, "--mask", self.put(mask, "mask.png"))
        colors = set(flat_data(out))
        self.assertGreater(len(colors), 1)
        self.assertLessEqual(len(colors), 33)
        self.assertTrue(all(p[3] == 255 for p in colors))

    def test_directional_lighting_palette_and_source_alpha(self):
        im = Image.new("RGBA", (3, 1), (255, 255, 255, 255))
        im.putpixel((2, 0), (55, 44, 33, 0))
        normals = Image.new("RGB", im.size)
        normals.putdata([(128, 128, 255), (255, 128, 128), (128, 128, 255)])
        args = ("light", self.put(im), "--normal", self.put(normals, "norm.png"), "--palette", "#123,#fff")
        for vector, expected in [(("0", "0", "2"), [255, 17]), (("3", "0", "0"), [17, 255])]:
            out = self.result_image(*args, "--direction", *vector)
            self.assertEqual([out.getpixel((x, 0))[0] for x in range(2)], expected)
            self.assertEqual(out.getpixel((2, 0))[3], 0)
        self.assertIn("error", self.cli(*args, "--direction", 0, 0, 0, status=2))

    def test_mismatched_dimensions_and_invalid_strength(self):
        base = self.put(Image.new("L", (3, 3)))
        small = self.put(Image.new("L", (1, 1)), "small.png")
        for args in [("normalmap", base, "--height", small), ("light", base, "--normal", small),
                     ("normalmap", base, "--strength", "-1")]:
            self.assertIn("error", self.cli(*args, status=2))
