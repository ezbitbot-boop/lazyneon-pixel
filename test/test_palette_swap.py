from PIL import Image

from cli_case import CliCase
from lnpx.img import open_rgba, pixels


class PaletteSwapTests(CliCase):
    def test_simultaneous_swap_preserves_alpha_and_unmapped_pixels(self):
        im = Image.new("RGBA", (4, 1))
        im.putdata([(255, 0, 0, 255), (0, 0, 255, 64), (255, 0, 0, 0), (254, 0, 0, 255)])
        source = self.put(im)
        mapping = self.root / "swap.json"
        mapping.write_text('{"#f00": "0000FF", "#00f": "#ff0000"}')
        report = self.cli("palette", "swap", source, "--map", mapping)
        self.assertEqual(report["changed_pixels"], 2)
        self.assertEqual(pixels(open_rgba(report["output"])), [
            (0, 0, 255, 255), (255, 0, 0, 64), (255, 0, 0, 0), (254, 0, 0, 255)])
        self.assertEqual(open_rgba(source).tobytes(), im.tobytes())

    def test_identity_and_absent_colours_change_nothing(self):
        source = self.put(Image.new("RGB", (2, 2), "white"))
        mapping = self.root / "swap.json"
        mapping.write_text('{"#000":"#abc", "#fff":"#ffffff"}')
        report = self.cli("palette", "swap", source, "--map", mapping, "-o", self.root / "copy.png")
        self.assertEqual(report["changed_pixels"], 0)
        self.assertEqual(open_rgba(report["output"]).tobytes(), open_rgba(source).tobytes())

    def test_invalid_maps_fail_before_writing(self):
        source = self.put(Image.new("RGB", (1, 1)))
        mapping = self.root / "swap.json"
        output = self.root / "out.png"
        for raw in ('{}', '[]', '{"#fff":2}', '{"red":"#abc"}', '{"#fff":"#rrr"}',
                    '{"#fff":"#000","#ffffff":"#123"}', '{"#fff":"#000","#fff":"#123"}'):
            with self.subTest(raw=raw):
                mapping.write_text(raw)
                err = self.cli("palette", "swap", source, "--map", mapping, "-o", output, status=2)
                self.assertNotIn("invalid choice", err["error"])
                self.assertFalse(output.exists())
