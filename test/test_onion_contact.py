from PIL import Image

from cli_case import CliCase
from lnpx.img import open_rgba
from lnpx.sheet import join


class OnionContactTests(CliCase):
    def poses(self):
        frames = []
        for x in range(3):
            im = Image.new("RGBA", (3, 3))
            im.putpixel((x, 1), (20, 90, 12, 255))
            frames.append(im)
        return frames

    def test_wrapped_neighbours_on_multirow_grid_from_sheet_or_paths(self):
        frames = self.poses()
        paths = [self.put(im, f"{i}.png") for i, im in enumerate(frames)]
        sheet = self.put(join(frames, cols=3), "poses.png")
        args = ["--format", "contact", "--cell", 192, "--cols", 2, "--bg", "#000", "--onion"]
        for source in ([sheet, "--frame", 3], paths):
            report = self.cli("preview", *source, *args)
            self.assertEqual(report["frames"], 3)
            out = open_rgba(report["output"])
            # First pose, then its next and previous neighbours, composited on black.
            self.assertEqual([out.getpixel((8 + 64 * x, 72))[:3] for x in range(3)],
                             [(20, 90, 12), (21, 42, 89), (89, 21, 21)])
            # Third pose starts the second row.
            self.assertGreater(out.height, 384)
            row_pitch = (out.height - 8) // 2
            self.assertEqual(out.getpixel((8 + 128, 72 + row_pitch))[:3], (20, 90, 12))

    def test_one_frame_has_no_ghost(self):
        path = self.put(self.poses()[0])
        plain = self.result_image("preview", path, "--format", "contact")
        onion = self.result_image("preview", path, "--format", "contact", "--onion")
        self.assertEqual(onion.tobytes(), plain.tobytes())

    def test_rejects_unequal_frames_and_animated_formats(self):
        first = self.put(self.poses()[0])
        other = self.put(Image.new("RGBA", (2, 3)), "smaller.png")
        result = self.cli("preview", first, other, "--format", "contact", "--onion", status=2)
        self.assertIn("dimensions", result["error"])
        result = self.cli("preview", first, "--format", "gif", "--onion", status=2)
        self.assertIn("contact", result["error"])
