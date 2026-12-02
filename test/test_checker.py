from PIL import Image

from cli_case import CliCase


class CheckerTests(CliCase):
    def test_intermediate_colours_share_the_same_checker_phase(self):
        im = Image.new("L", (5, 3))
        im.putdata([120, 135, 120, 135, 120] * 3)
        source = self.put(im)
        for cmd, option in (("dither", "--algo"), ("quantize", "--dither")):
            output = self.result_image(cmd, source, "--palette", "#000,#fff", "--space", "rgb", option, "checker")
            for y in range(3):
                for x in range(5):
                    self.assertEqual(output.getpixel((x, y))[0], 255 * ((x + y) % 2))

    def test_exact_colours_and_alpha_threshold(self):
        im = Image.new("RGBA", (4, 1))
        im.putdata([(34, 51, 68, 128), (34, 51, 68, 255), (0, 0, 0, 127), (255, 255, 255, 255)])
        out = self.result_image("dither", self.put(im), "--palette", "#000,#234,#fff", "--algo", "checker")
        self.assertEqual(out.getpixel((0, 0)), (34, 51, 68, 255))
        self.assertEqual(out.getpixel((1, 0)), (34, 51, 68, 255))
        self.assertEqual(out.getpixel((2, 0)), (0, 0, 0, 0))
        self.assertEqual(out.getpixel((3, 0)), (255, 255, 255, 255))

    def test_zero_strength_and_single_swatch(self):
        source = self.put(Image.new("RGB", (4, 4), (128, 128, 128)))
        for palette, strength in (("#000,#fff", "0"), ("#663344", "1")):
            args = ["dither", source, "--palette", palette]
            plain = self.result_image(*args, "--algo", "none")
            checker = self.result_image(*args, "--algo", "checker", "--strength", strength)
            self.assertEqual(checker.tobytes(), plain.tobytes())
