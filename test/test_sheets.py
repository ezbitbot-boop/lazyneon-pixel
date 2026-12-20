import json
from pathlib import Path

from PIL import Image

from cli_case import CliCase
from fixtures import character, gradient_tile, icon, walk_sheet
from lnpx.img import open_rgba


class SheetTests(CliCase):
    def test_split_join_roundtrip_with_gutters(self):
        paths = [self.put(character(phase=i), f"{i}.png") for i in range(3)]
        sheet = self.cli("sheet", "join", *paths, "--cols", 2, "--margin", 1, "--spacing", 2,
                         "-o", self.root / "sheet.png")
        split = self.cli("sheet", "split", sheet["output"], "--frame", 32, "--margin", 1, "--spacing", 2)
        self.assertEqual(split["count"], 3)
        for path, recovered in zip(paths, split["frames"]):
            self.assertEqual(open_rgba(path).tobytes(), open_rgba(recovered).tobytes())

    def test_rejects_partial_grid(self):
        path = self.put(Image.new("RGB", (15, 4)))
        self.assertIn("error", self.cli("sheet", "split", path, "--frame", "4x4", status=2))
        self.assertIn("error", self.cli("sheet", "export", path, "--frame", "4x4", status=2))

    def test_align_rejects_uneven_inferred_frames_before_overwriting(self):
        path = self.put(Image.new("RGBA", (6, 1), "red"))
        original = path.read_bytes()
        self.assertIn("error", self.cli("sheet", "align", path, "--frames", 4, status=2))
        self.assertEqual(path.read_bytes(), original)
        subset = self.result_image("sheet", "align", path, "--frame", 1, "--frames", 4,
                                   "-o", self.root / "subset.png")
        self.assertEqual(subset.size, (4, 1))

    def test_frame_alignment_and_onion_strip(self):
        path = self.put(walk_sheet(3, drift=1))
        result = self.cli("sheet", "align", path, "--frame", 32, "-o", self.root / "aligned.png")
        self.assertEqual(result["shifts"][-1], [-2, 0])
        strip = self.result_image("sheet", "strip", path, "--frame", 32, "--onion")
        self.assertGreater(strip.width, 3 * 32 * 4)

    def test_atlas_formats_layouts_and_relative_texture(self):
        path = self.put(walk_sheet())
        meta = self.root / "metadata" / "walk.json"
        for dialect in ("aseprite", "texturepacker"):
            for layout in ("hash", "array"):
                args = ["--tag", "walk", "--duration", 80] if dialect == "aseprite" else []
                self.cli("sheet", "export", path, "--frame", 32, "--frames", 3, "--format", dialect,
                         "--layout", layout, "-o", meta, *args)
                doc = json.loads(meta.read_text())
                self.assertEqual((meta.parent / doc["meta"]["image"]).resolve(), path.resolve())
                records = list(doc["frames"].values()) if layout == "hash" else doc["frames"]
                self.assertEqual(records[2]["frame"], dict(x=64, y=0, w=32, h=32))
                if dialect == "aseprite":
                    self.assertEqual(records[1]["duration"], 80)
                    self.assertEqual(doc["meta"]["frameTags"][0]["to"], 2)
                else:
                    self.assertEqual(records[2]["pivot"], dict(x=.5, y=.5))
                self.assertEqual(self.cli("sheet", "validate", meta)["format"], dialect)

    def test_texturepacker_rotated_frame_keeps_unrotated_size_and_occupies_swapped_area(self):
        # TexturePacker JSON: frame.w/h are the unrotated sprite size; a rotated sprite
        # occupies h x w on the texture (pixi.js Spritesheet and Phaser read it this way).
        texture = self.put(Image.new("RGBA", (5, 2)), "packed.png")
        def record(x, w, h, rotated, trimmed=False, sx=0, full=None):
            return {"frame": dict(x=x, y=0, w=w, h=h), "rotated": rotated, "trimmed": trimmed,
                    "spriteSourceSize": dict(x=sx, y=0, w=w, h=h), "sourceSize": full or dict(w=w, h=h)}
        def errors(frames, status=1):
            meta = self.root / "packed.json"
            meta.write_text(json.dumps({"frames": frames, "meta": {"image": texture.name, "size": dict(w=5, h=2)}}))
            return self.cli("sheet", "validate", meta, "--format", "texturepacker", status=status)["errors"]
        self.assertEqual(errors({"tall": record(0, 2, 3, True),
                                 "trim": record(3, 2, 2, True, True, 1, dict(w=4, h=2))}, status=0), [])
        self.assertTrue(any("overlaps" in e for e in errors({"tall": record(0, 2, 3, True), "box": record(2, 2, 2, False)})))
        self.assertTrue(any("outside texture" in e for e in errors({"tall": record(3, 2, 3, True)})))
        # The old reading (frame = packed area, source = swapped) no longer passes.
        swapped = dict(record(0, 3, 2, True), spriteSourceSize=dict(x=0, y=0, w=2, h=3), sourceSize=dict(w=2, h=3))
        self.assertTrue(errors({"tall": swapped}))

    def test_atlas_detects_geometry_timing_and_tag_corruption(self):
        path = self.put(walk_sheet())
        meta = Path(self.cli("sheet", "export", path, "--frame", 32, "--layout", "array",
                             "--tag", "walk")["output"])
        doc = json.loads(meta.read_text())
        doc["frames"][0]["frame"]["x"] = 32
        doc["frames"][2]["duration"] = 0
        doc["frames"][3]["frame"]["x"] += 1
        doc["meta"]["frameTags"][0]["to"] = 4
        meta.write_text(json.dumps(doc))
        errors = self.cli("sheet", "validate", meta, status=1)["errors"]
        for problem in ("overlaps", "duration", "outside texture", "tag"):
            self.assertTrue(any(problem in error for error in errors))

    def test_anim_decodes_each_frame_with_alpha_and_timing(self):
        frames = [self.put(character(phase=i), f"frame{i}.png") for i in range(3)]
        for kind in ("gif", "apng"):
            result = self.cli("preview", *frames, "--format", kind, "--scale", 1, "--fps", 10,
                              "--bg", "none", "--no-labels")
            with Image.open(result["output"]) as im:
                self.assertEqual(im.n_frames, 3)
                for index, path in enumerate(frames):
                    im.seek(index)
                    self.assertEqual(im.info["duration"], 100)
                    self.assertEqual(im.convert("RGBA").tobytes(), open_rgba(path).tobytes())

    def test_labels_fit_small_art(self):
        path = self.put(icon(8, 8), "very-long-frame-name.png")
        out = self.result_image("preview", path, "--scale", 1, "--format", "apng")
        self.assertGreater(out.width, 120)
        self.assertGreater(out.height, 26)
        self.assertIsNotNone(out.convert("L").crop((100, 8, out.width, out.height)).point(lambda x: 255 if x < 50 else 0).getbbox())

    def test_contact_from_paths_or_sheet(self):
        paths = [self.put(character(phase=i), f"{i}.png") for i in range(2)]
        out = self.result_image("contact", *paths, "--cols", 1, "-o", self.root / "contact.png")
        self.assertGreater(out.height, 2 * 192)
        res = self.cli("preview", self.put(walk_sheet()), "--frame", 32, "--format", "contact")
        self.assertEqual(res["frames"], 4)
        self.assertGreater(open_rgba(res["output"]).width, 4 * 192)


class TileTests(CliCase):
    def test_seam_wrap_and_offset(self):
        im = gradient_tile()
        path = self.put(im)
        self.assertTrue(self.cli("tile", "check", path, "--axes", "y")["pass"])
        self.assertFalse(self.cli("tile", "check", path, status=1)["x"]["pass"])
        out = self.result_image("tile", "preview", path, "--scale", 1)
        self.assertEqual(out.size, (96, 96))
        self.assertEqual(out.crop((32, 32, 64, 64)).tobytes(), im.tobytes())
        offset = self.result_image("tile", "offset", path)
        self.assertEqual(offset.getpixel((16, 16)), im.getpixel((0, 0)))

    def test_templates_require_each_occupied_mask(self):
        for count in (16, 47):
            path = self.put(Image.new("RGBA", (count * 2, 2), "green"))
            args = ["tile", "template", path, "--template", count, "--frame", 2]
            self.assertTrue(self.cli(*args)["pass"])
            im = open_rgba(path)
            im.paste((0, 0, 0, 0), (0, 0, 2, 2))
            im.save(path)
            self.assertEqual(self.cli(*args, status=1)["missing"], [0])
        masks = self.root / "masks.json"
        masks.write_text(json.dumps([0] * 47))
        result = self.cli(*args, "--masks", masks, status=1)
        self.assertEqual(len(result["missing"]), 46)
        self.assertTrue(result["errors"])


class ContactCaptionTests(CliCase):
    def test_all_frame_captions_survive_rendering(self):
        from lnpx.img import label_strip
        path = self.put(walk_sheet(), "walk.png")
        out = self.result_image("preview", path, "--frame", 32, "--format", "contact")
        for i in range(4):
            expected = label_strip(192, [f"walk {i+1}/4", "32x32 x6  4 colours"], size=18)
            x = 8 + i * 200
            actual = out.crop((x, 200, x + expected.width, 200 + expected.height))
            self.assertEqual(actual.tobytes(), expected.tobytes())


class AtlasGridTests(CliCase):
    def test_grid_rejects_frames_inside_trailing_margins(self):
        path = self.put(Image.new("RGBA", (6, 6), "green"))
        grid = ["--frame", 2, "--margin", 2]
        meta = Path(self.cli("sheet", "export", path, *grid)["output"])
        self.assertTrue(self.cli("sheet", "validate", meta, *grid)["pass"])
        doc = json.loads(meta.read_text())
        rect = next(iter(doc["frames"].values()))["frame"]
        for x, y in [(4, 2), (2, 4)]:
            with self.subTest(x=x, y=y):
                rect.update(x=x, y=y)
                meta.write_text(json.dumps(doc))
                result = self.cli("sheet", "validate", meta, *grid, status=1)
                self.assertTrue(any("grid" in error for error in result["errors"]))

    def test_check_declared_grid_and_count_with_gutters(self):
        frames = [self.put(character(phase=i), f"{i}.png") for i in range(2)]
        image = self.cli("sheet", "join", *frames, "--margin", 2, "--spacing", 3,
                         "-o", self.root / "walk.png")["output"]
        grid = ["--frame", 32, "--margin", 2, "--spacing", 3]
        meta = Path(self.cli("sheet", "export", image, *grid)["output"])
        self.assertTrue(self.cli("sheet", "validate", meta, *grid, "--frames", 2)["pass"])
        doc = json.loads(meta.read_text())
        next(iter(doc["frames"].values()))["frame"]["x"] += 1
        meta.write_text(json.dumps(doc))
        # One pixel into the gutter still fits inside the texture and misses its neighbours.
        self.assertTrue(self.cli("sheet", "validate", meta)["pass"])
        result = self.cli("sheet", "validate", meta, *grid, "--frames", 3, status=1)
        self.assertTrue(any("grid" in issue for issue in result["errors"]))
        self.assertTrue(any("expected 3 frames" in issue for issue in result["errors"]))
