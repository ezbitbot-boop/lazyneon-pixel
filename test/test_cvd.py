import json

from PIL import Image

from cli_case import CliCase
from lnpx.img import open_rgba


class CvdTests(CliCase):
    def test_red_primary_in_linear_srgb_and_alpha(self):
        im = Image.new("RGBA", (2, 1), (255, 0, 0, 99))
        im.putpixel((1, 0), (100, 42, 7, 0))
        path = self.put(im)
        for mode, rgb in [("protan", (109, 95, 0)), ("deutan", (163, 144, 0)), ("tritan", (255, 0, 15))]:
            out = self.root / "preview.png"
            report = self.cli("cvd", path, "--mode", mode, "-o", out)
            self.assertEqual(report["color_count"], 1)
            self.assertEqual(open_rgba(out).getpixel((0, 0)), (*rgb, 99))
            self.assertEqual(open_rgba(out).getpixel((1, 0))[3], 0)

    def test_collapse_pair_and_strict_threshold(self):
        args = ("cvd", "--mode", "protan", "--palette", "#ff0000,#006d00,#fff")
        report = self.cli(*args, "--threshold", "6", status=1)
        self.assertEqual([p["colors"] for p in report["collisions"]], [["#006d00", "#ff0000"]])
        self.assertLess(report["collisions"][0]["delta_e"], 6)
        self.assertEqual(self.cli(*args, "--threshold", 0)["collisions"], [])

    def test_optional_gate_matches_palette_report_and_spec_override(self):
        im = Image.new("RGB", (2, 1), "red")
        im.putpixel((1, 0), (0, 109, 0))
        args = ("validate", self.put(im), "--size", "2x1")
        self.assertTrue(self.cli(*args)["pass"])
        result = self.cli(*args, "--cvd", "--cvd-threshold", 6, status=1)
        self.assertIn("cvd", result["failed"])
        self.assertEqual(set(result["metrics"]["cvd"]), {"protan", "deutan", "tritan"})
        spec = self.root / "spec.json"
        spec.write_text(json.dumps({"cvd": "protan", "cvd_threshold": 6}))
        self.assertTrue(self.cli(*args, "--spec", spec, "--cvd-threshold", 0)["pass"])

    def test_bad_threshold_or_ambiguous_preview(self):
        self.assertIn("error", self.cli("cvd", "--palette", "#fff", "--threshold", "-1", status=2))
        self.assertIn("error", self.cli("cvd", "--palette", "#fff", "-o", self.root / "x.png", status=2))
