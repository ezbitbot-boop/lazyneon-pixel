"""First-frame palette exchange using the public Aseprite file format. Cel data is skipped on read."""
from __future__ import annotations

import io
import struct
import zlib


def _take(stream, n):
    data = stream.read(n)
    if len(data) != n:
        raise ValueError("truncated Aseprite data")
    return data


def _fields(stream, fmt):
    return struct.unpack(fmt, _take(stream, struct.calcsize(fmt)))


def _modern(data, colors):
    size, first, last = _fields(data, "<III8x")
    if not first <= last < size:
        raise ValueError("invalid palette index range")
    for index in range(first, last + 1):
        flags, r, g, b, alpha = _fields(data, "<H4B")
        colors[index] = (r, g, b) if alpha else None
        if flags & 1:
            length, = _fields(data, "<H")
            _take(data, length)


def _legacy(data, colors, six_bit):
    packets, = _fields(data, "<H")
    index = 0
    for _ in range(packets):
        skip, count = _fields(data, "<BB")
        index += skip
        for _ in range(count or 256):
            rgb = _fields(data, "<BBB")
            colors[index] = tuple(round(c * 255 / 63) for c in rgb) if six_bit else rgb
            index += 1


def read(path):
    modern, legacy = {}, {}
    with path.open("rb") as stream:
        size, magic, frames = _fields(stream, "<IHH")
        if magic != 0xA5E0 or not frames or size != path.stat().st_size:
            raise ValueError("invalid Aseprite header")
        stream.seek(128)
        length, magic, old, new = _fields(stream, "<IHH4xI")
        end = 128 + length
        if magic != 0xF1FA or length < 16 or end > size:
            raise ValueError("invalid Aseprite frame")
        for _ in range(new or old):
            length, kind = _fields(stream, "<IH")
            if length < 6 or stream.tell() + length - 6 > end:
                raise ValueError("invalid Aseprite chunk length")
            if kind in (0x2019, 4, 0x11):
                data = io.BytesIO(_take(stream, length - 6))
                if kind == 0x2019:
                    _modern(data, modern)
                else:
                    _legacy(data, legacy, kind == 0x11)
            else:
                stream.seek(length - 6, 1)
    entries = modern or legacy
    return [entries[i] for i in sorted(entries) if entries[i] is not None]


def write(path, colors):
    """A one-row RGBA swatch sprite with a named layer and a palette chunk."""
    def chunk(kind, payload):
        return struct.pack("<IH", len(payload) + 6, kind) + payload

    n = len(colors)
    if not 1 <= n <= 65535:
        raise ValueError("Aseprite swatch width must fit in 1–65535 pixels")
    rgba = [bytes((*rgb, 255)) for rgb in colors]
    palette = struct.pack("<III8x", n, 0, n - 1) + b"".join(b"\0\0" + px for px in rgba)
    layer = struct.pack("<6HB3xH", 3, 0, 0, 0, 0, 0, 255, 7) + b"Palette"
    cel = struct.pack("<HhhBHh5xHH", 0, 0, 0, 255, 2, 0, n, 1) + zlib.compress(b"".join(rgba))
    chunks = chunk(0x2019, palette) + chunk(0x2004, layer) + chunk(0x2005, cel)
    frame = struct.pack("<IHHH2xI", len(chunks) + 16, 0xF1FA, 3, 100, 3) + chunks
    header = struct.pack("<I5HIH12xHBB", 128 + len(frame), 0xA5E0, 1, n, 1, 32, 1, 100, n, 1, 1)
    path.write_bytes(header.ljust(128, b"\0") + frame)
