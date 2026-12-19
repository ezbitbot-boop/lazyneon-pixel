import struct
import zlib

from cli_case import CliCase
from lnpx.color import parse_hex


class PaletteExchangeTests(CliCase):
    def test_utf8_bom_preserves_first_colour_and_format_headers(self):
        for suffix in ("hex", "gpl", "pal", "json", "txt"):
            with self.subTest(suffix=suffix):
                path = self.root / f"tones.{suffix}"
                self.cli("palette", "show", "#0f30ac,#fedf14", "-o", path)
                path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8-sig")
                self.assertEqual(self.cli("palette", "show", path)["colors"], ["#0f30ac", "#fedf14"])

    def test_aseprite_contains_a_decodable_swatch_cel(self):
        path = self.root / "tones.ase"
        source = self.root / "tones.hex"
        self.cli("palette", "ramp", "#4a7bd0", "--steps", 16, "-o", source)
        original = self.cli("palette", "show", source, "-o", path)["colors"]
        self.assertEqual(self.cli("palette", "show", path)["colors"], original)
        data = path.read_bytes()
        size, magic, frames, width, height, depth = struct.unpack_from("<I5H", data)
        self.assertEqual((size, magic, frames, width, height, depth), (len(data), 0xA5E0, 1, 16, 1, 32))
        offset = 144
        chunks = {}
        while offset < size:
            length, kind = struct.unpack_from("<IH", data, offset)
            chunks[kind] = data[offset + 6:offset + length]
            offset += length
        self.assertEqual(zlib.decompress(chunks[0x2005][20:]),
                         b"".join(bytes((*parse_hex(c), 255)) for c in original))

    def test_legacy_palette_and_truncation(self):
        path = self.root / "old.aseprite"
        packet = struct.pack("<HBB6B", 1, 0, 2, 0, 0, 0, 63, 32, 0)
        chunk = struct.pack("<IH", 6 + len(packet), 0x11) + packet
        frame = struct.pack("<IHH8x", 16 + len(chunk), 0xF1FA, 1) + chunk
        header = struct.pack("<I5H", 128 + len(frame), 0xA5E0, 1, 2, 1, 8).ljust(128, b"\0")
        path.write_bytes(header + frame)
        self.assertEqual(self.cli("palette", "show", path)["colors"], ["#000000", "#ff8200"])
        path.write_bytes(header + frame[:-2])
        self.assertIn("error", self.cli("palette", "show", path, status=2))

    def test_png_palette_preserves_exact_order_without_label_ink(self):
        path = self.root / "swatches.png"
        expected = self.cli("palette", "show", "gameboy-bgb", "-o", path)["colors"]
        self.assertEqual(self.cli("palette", "show", path)["colors"], expected)
