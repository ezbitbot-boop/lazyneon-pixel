from pathlib import Path

from PIL import Image

from cli_case import CliCase


class BitmapFontTests(CliCase):
    def sheet(self):
        im = Image.new("RGBA", (8, 8))
        im.paste((240, 10, 50, 255), (1, 1, 2, 4))
        im.paste((30, 60, 80, 125), (4, 0, 7, 3))
        return self.put(im, "glyph sheet.png")

    def test_export_monospaced_metrics_page_and_blank_glyph(self):
        sheet = self.sheet()
        target = self.root / "nested" / "atlas.fnt"
        report = self.cli("font", "export", sheet, "--cell", 4, "--chars", "I한 ", "-o", target)
        self.assertEqual(Path(report["output"]), target)
        self.assertIn('page id=0 file="../glyph sheet.png"', target.read_text())
        glyphs = report["glyphs"]
        self.assertEqual([g["id"] for g in glyphs], list(map(ord, "I한 ")))
        self.assertEqual([g["xadvance"] for g in glyphs], [4, 4, 4])
        self.assertEqual([glyphs[0][k] for k in ("x", "y", "width", "height", "xoffset", "yoffset")],
                         [1, 1, 1, 3, 1, 1])
        self.assertEqual(glyphs[2]["width"], 0)
        out = self.result_image("font", "render", target, "--text", "한 I\nI")
        self.assertEqual(out.size, (12, 8))
        self.assertEqual(out.getpixel((0, 0)), (30, 60, 80, 125))
        self.assertEqual(out.getpixel((9, 1)), (240, 10, 50, 255))
        self.assertEqual(out.getpixel((1, 5)), (240, 10, 50, 255))

    def test_proportional_sheet_and_metadata_render_match(self):
        sheet = self.sheet()
        args = ("--cell", 4, "--chars", "I한 ", "--proportional")
        report = self.cli("font", "export", sheet, *args)
        self.assertEqual([g["xadvance"] for g in report["glyphs"]], [2, 4, 2])
        text = ("--text", "I한 I")
        direct = self.result_image("font", "render", sheet, *args, *text)
        back = self.result_image("font", "render", report["output"], *text)
        self.assertEqual(direct.size, (10, 4))
        self.assertEqual(direct.tobytes(), back.tobytes())
        self.assertEqual(back.getpixel((0, 1)), (240, 10, 50, 255))
        self.assertEqual(back.getpixel((2, 0)), (30, 60, 80, 125))

    def test_grid_and_missing_glyph_errors(self):
        path = self.sheet()
        for cell, chars in [(3, "A"), (4, "AA"), (4, "ABCDE"), (4, "")]:
            self.assertIn("error", self.cli("font", "export", path, "--cell", cell, "--chars", chars, status=2))
        self.assertIn("error", self.cli("font", "render", path, "--cell", 4, "--chars", "AB",
                                        "--text", "C", status=2))

    def test_descriptor_rejects_wrong_texture_dimensions_or_rect(self):
        report = self.cli("font", "export", self.sheet(), "--cell", 4, "--chars", "A")
        path = Path(report["output"])
        original = path.read_text()
        for old, new in [("scaleW=8", "scaleW=7"), ("width=1", "width=12"), ("pages=1", "pages=2"),
                         ("char id=65", "char id=12345678901234567890")]:
            path.write_text(original.replace(old, new))
            self.assertIn("error", self.cli("font", "render", path, "--text", "A", status=2))
