from PIL import Image

from cli_case import CliCase


class OutlineTests(CliCase):
    def test_four_or_eight_neighbours_without_growth(self):
        im = Image.new("RGBA", (5, 5))
        im.putpixel((2, 2), (200, 100, 40, 128))
        path = self.put(im)
        for flags, count in [((), 4), (("--diagonal",), 8)]:
            out = self.result_image("outline", path, "--color", "#123", *flags)
            self.assertEqual(out.size, im.size)
            self.assertEqual(out.getpixel((2, 2)), im.getpixel((2, 2)))
            self.assertEqual(dict((p, n) for n, p in out.getcolors())[(17, 34, 51, 255)], count)

    def test_inner_on_canvas_edge_and_around_hole(self):
        im = Image.new("RGBA", (5, 5), "white")
        im.putpixel((2, 2), (0, 0, 0, 0))
        out = self.result_image("outline", self.put(im), "--position", "inner")
        self.assertEqual(out.getpixel((0, 0)), (0, 0, 0, 255))
        self.assertEqual(out.getpixel((1, 2)), (0, 0, 0, 255))
        self.assertEqual(out.getpixel((1, 1)), (255, 255, 255, 255))
        self.assertEqual(out.getpixel((2, 2))[3], 0)

    def test_selout_tracks_adjacent_fill_with_or_without_palette(self):
        im = Image.new("RGBA", (4, 3))
        im.putpixel((1, 1), (255, 0, 0, 255))
        im.putpixel((2, 1), (0, 255, 0, 255))
        path = self.put(im)
        out = self.result_image("outline", path, "--selout", "--palette", "#800000,#008000")
        self.assertEqual(out.getpixel((1, 0)), (128, 0, 0, 255))
        self.assertEqual(out.getpixel((2, 0)), (0, 128, 0, 255))
        out = self.result_image("outline", path, "--selout", "--position", "inner")
        self.assertLess(out.getpixel((1, 1))[0], 255)
        self.assertNotEqual(out.getpixel((1, 1)), out.getpixel((2, 1)))
