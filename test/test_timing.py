import json

from cli_case import CliCase


class TimingTests(CliCase):
    def atlas(self, frames):
        path = self.root / "cycle.json"
        path.write_text(json.dumps({"frames": frames}))
        return path

    def test_hash_and_array_order_and_hold_lengths(self):
        frames = {"pose_2": {"duration": 40}, "pose_10": {"duration": 120}, "pose_1": {"duration": 80}}
        for layout in (frames, [dict(filename=k, **v) for k, v in frames.items()]):
            result = self.cli("sheet", "timing", self.atlas(layout), "--tick-ms", 40,
                              "--min-ms", 40, "--max-ms", 120)
            self.assertTrue(result["pass"])
            self.assertEqual(result["total_ms"], 240)
            self.assertEqual([f["name"] for f in result["frames"]], list(frames))
            self.assertEqual([f["start_ms"] for f in result["frames"]], [0, 40, 160])
            self.assertEqual([f["ticks"] for f in result["frames"]], [1, 3, 2])

    def test_bounds_and_off_tick_frames_are_located(self):
        frames = {name: {"duration": n} for name, n in (("short", 10), ("off", 55), ("long", 160))}
        result = self.cli("sheet", "timing", self.atlas(frames), "--min-ms", 20, "--max-ms", 100,
                          "--tick-ms", 10, status=1)
        self.assertFalse(result["pass"])
        self.assertEqual(result["total_ms"], 225)
        self.assertEqual([f["issues"] for f in result["frames"]],
                         [["below_min"], ["off_tick"], ["above_max"]])
        self.assertIsNone(result["frames"][1]["ticks"])

    def test_missing_or_noninteger_duration_breaks_elapsed_time(self):
        for record in ({}, {"duration": False}, {"duration": 2.5}, {"duration": -1}, {"duration": 0}):
            frames = {"first": record, "next": {"duration": 1234}}
            result = self.cli("sheet", "timing", self.atlas(frames), status=1)
            self.assertEqual(result["frames"][0]["issues"], ["invalid_duration"])
            self.assertIsNone(result["frames"][0]["duration_ms"])
            self.assertIsNone(result["frames"][1]["start_ms"])
            self.assertIsNone(result["total_ms"])
            self.assertEqual(result["frames"][1]["issues"], [])

    def test_invalid_input_or_thresholds(self):
        valid = self.atlas({"pose": {"duration": 10}})
        self.assertIn("error", self.cli("sheet", "timing", valid, "--min-ms", 20, "--max-ms", 10, status=2))
        self.assertIn("error", self.cli("sheet", "timing", valid, "--tick-ms", 0, status=2))
        for frames in ([], "invalid", [None], {"bad": 0}):
            self.assertIn("error", self.cli("sheet", "timing", self.atlas(frames), status=2))
