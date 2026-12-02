from PIL import Image

from cli_case import CliCase


class IsoTests(CliCase):
    def diamond(self, w, h):
        im = Image.new("RGBA", (w + 6, h + 4))
        for y in range(h):
            inset = abs(h // 2 - 1 - y) * 2 if y < h // 2 else (y - h // 2) * 2
            for x in range(inset, w - inset):
                im.putpixel((3+x, 2+y), (100, 70, 30, 255))
        return im

    def test_standard_padded_diamonds(self):
        for w, h in [(32, 16), (64, 32), (8, 4)]:
            result = self.cli("iso", self.put(self.diamond(w, h)), "--footprint", f"{w}x{h}")
            self.assertEqual(result["size"], [w, h])
            self.assertEqual(result["bbox"], [3, 2, 3+w, 2+h])
            self.assertEqual(result["off_ratio_steps"], [])

    def test_wrong_size_and_one_bad_step(self):
        im = self.diamond(32, 16)
        im.putpixel((4, 8), (100, 70, 30, 255))
        result = self.cli("iso", self.put(im), "--footprint", "64x32", status=1)
        self.assertFalse(result["size_ok"])
        self.assertIn({"at": [4, 8], "edge": "left", "dx": -3, "expected_dx": -2},
                      result["off_ratio_steps"])

    def test_both_line_slopes_and_wrong_run(self):
        for sign in [1, -1]:
            im = Image.new("RGBA", (10, 5))
            for y in range(5):
                x = 2*y if sign == 1 else 8-2*y
                im.paste("white", (x, y, x+2, y+1))
            path = self.put(im)
            self.assertTrue(self.cli("iso", path, "--mode", "line")["pass"])
            im.putpixel((x+1, 4), (0, 0, 0, 0))
            result = self.cli("iso", self.put(im), "--mode", "line", status=1)
            self.assertTrue(any(step.get("run") == 1 for step in result["off_ratio_steps"]))

    def test_empty_gap_and_rectangle(self):
        im = Image.new("RGBA", (8, 4))
        self.assertFalse(self.cli("iso", self.put(im), status=1)["pass"])
        im.paste("white", (0, 0, 8, 4))
        self.assertFalse(self.cli("iso", self.put(im), status=1)["pass"])
        im.paste(0, (0, 1, 8, 2))
        self.assertTrue(self.cli("iso", self.put(im), status=1)["off_ratio_steps"])
