import json

from PIL import Image

from cli_case import CliCase
from fixtures import character, gradient_tile, icon, photo, walk_sheet


class ValidationTests(CliCase):
    def test_native_icon_and_lenient_grid(self):
        path = self.put(icon())
        args = ["validate", path, "--kind", "icon", "--size", 32, "--transparent", "require"]
        self.assertTrue(self.cli(*args)["pass"])
        self.put(icon().resize((96, 96), Image.Resampling.NEAREST))
        res = self.cli(*args, status=1)
        self.assertTrue(res["pass_lenient"])
        self.assertEqual(res["failed"], ["canvas_size"])
        self.assertEqual(res["fixes"][0]["check"], "canvas_size")
        self.assertTrue(self.cli(*args, "--allow-upscale")["pass"])

    def test_bad_palette_alpha_and_color_budget(self):
        image = icon()
        image.putpixel((0, 0), (1, 1, 1, 127))
        report = self.cli("validate", self.put(image), "--size", 32, "--palette", "1bit",
                          "--palette-exact", "--transparent", "require", status=1)
        self.assertEqual(set(report["failed"]), {"no_semi_transparent", "in_palette", "color_limit"})
        self.assertEqual(set(report["failed"]), {f["check"] for f in report["fixes"]})

    def test_walk_and_frozen_frames(self):
        path = self.put(walk_sheet())
        args = ["validate", path, "--kind", "sprite", "--size", 32, "--frames", 4, "--transparent", "require"]
        self.assertEqual(self.cli(*args)["metrics"]["sprite"]["distinct_frames"], 3)
        sheet = Image.new("RGBA", (128, 32))
        for i in range(4):
            sheet.paste(character(), (32*i, 0))
        self.put(sheet)
        self.assertEqual(self.cli(*args, status=1)["failed"], ["animated"])

    def test_hidden_rgb_does_not_animate_a_frozen_sprite(self):
        sheet = Image.new("RGBA", (64, 32))
        sheet.paste(character(), (0, 0))
        sheet.paste(character(), (32, 0))
        sheet.putpixel((32, 0), (255, 0, 0, 0))
        result = self.cli("validate", self.put(sheet), "--kind", "sprite", "--size", 32, "--frames", 2, status=1)
        self.assertEqual(result["failed"], ["animated"])
        self.assertEqual(result["metrics"]["sprite"]["distinct_frames"], 1)
        self.assertIsNone(result["metrics"]["sprite"]["loop_ratio"])

    def test_photo_identity_and_unrelated_colors(self):
        src = self.put(photo(24, 24))
        args = ["--kind", "photo", "--size", 24, "--input", src]
        metrics = self.cli("validate", src, *args)["metrics"]
        self.assertEqual((metrics["ssim"], metrics["luma_corr"], metrics["color_de_8x8"]), (1, 1, 0))
        bad = self.put(Image.new("RGB", (24, 24), "red"), "bad.png")
        self.assertIn("color_fidelity", self.cli("validate", bad, *args, status=1)["failed"])

    def test_tile_x_seam_from_spec(self):
        spec = self.root / "spec.json"
        spec.write_text(json.dumps(dict(kind="tile", size="32x32", transparent=False, seamless=["x", "y"])))
        res = self.cli("validate", self.put(gradient_tile()), "--spec", spec, status=1)
        self.assertEqual(res["failed"], ["seamless_x"])

    def test_missing_and_corrupt_files(self):
        p = self.root / "missing.png"
        self.assertEqual(self.cli("validate", p, status=1)["failed"], ["present"])
        p.write_bytes(b"broken")
        self.assertEqual(self.cli("validate", p, "--style", status=1)["failed"], ["decodable"])

    def test_partial_frame_without_size(self):
        self.assertIn("frame_grid", self.cli("validate", self.put(icon()), "--frames", 3, status=1)["failed"])

    def test_bad_usage_is_json(self):
        self.assertIn("error", self.cli("validate", "--size", "2x0", status=2))
        self.assertIn("error", self.cli("validate", "x", "--size", "2x0", status=2))

    def test_route_by_asset_and_cost(self):
        for task, wanted in [("icon", "Neon"), ("초상화", "Neon"), ("animation", "Neon"),
                             ("tile", "Neon"), ("photo", "Neon"), ("long game kit", "Carbon")]:
            with self.subTest(task=task):
                result = self.cli("route", task, "--quality")
                self.assertTrue(result["route"][0].startswith(wanted))
                self.assertEqual(any("Carbon" in s for s in result["route"][1:]), task in ("animation", "tile", "photo"))
                self.assertNotIn("paid_option", result)
        self.assertIn("Fable", self.cli("route", "icon", "--paid", "fable")["paid_option"])

    def test_related_animation_first_pose_gates(self):
        walk = self.put(walk_sheet())
        idle = self.put(character(), "idle.png")
        args = ["validate", walk, "--kind", "sprite", "--size", 32, "--frames", 4, "--related", idle]
        checks = {c["name"]: c["value"] for c in self.cli(*args)["checks"]}
        self.assertEqual(checks["cross_anim_iou"], 1)
        self.assertEqual(checks["cross_anim_palette_overlap"], 1)
        self.put(Image.new("RGBA", (32, 32)), "idle.png")
        self.assertEqual(self.cli(*args, status=1)["failed"], ["cross_anim_iou", "cross_anim_palette_overlap"])

    def test_photo_reference_scores(self):
        # Recorded on the same synthetic input with the independent benchmark scorer.
        src = photo(37, 29)
        ref = self.put(src)
        small = src.resize((17, 15), Image.Resampling.BOX).quantize(8).convert("RGB")
        scores = self.cli("validate", self.put(small, "small.png"), "--kind", "photo", "--input", ref)["metrics"]
        self.assertAlmostEqual(scores["ssim"], 0.9788, places=4)
        self.assertAlmostEqual(scores["luma_corr"], 0.9935, places=4)
        self.assertAlmostEqual(scores["color_de_8x8"], 6.88, places=2)

    def test_invalid_spec_types_and_nonfinite_numbers(self):
        spec = self.root / "bad.json"
        for field, bad in [("size", 32), ("palette", [123]), ("anim", []), ("ssim_min", "low"),
                           ("seamless", [3]), ("allow_upscale", "false")]:
            spec.write_text(json.dumps({field: bad}))
            self.assertIn("error", self.cli("validate", "sprite.png", "--spec", spec, status=2))
        self.assertIn("error", self.cli("contrast", "#000", "#fff", "--minimum", "nan", status=2))

    def test_portrait_motion_and_photo_conversion_route_to_repair(self):
        for task in ("portrait walk animation", "photo to pixel portrait"):
            self.assertTrue(any(s.startswith("Carbon") for s in self.cli("route", task)["route"]))
