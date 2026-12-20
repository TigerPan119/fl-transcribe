import math
import struct

from .live import parse
from .makeflp import _event, _uint
from .read import read


def fx2(mix, slot, low=0, high=0, cut=1000, peaks=()):
    # Native Fruity Parametric EQ 2, two shelves plus up to five bell bands.
    assert 0 <= len(peaks) <= 5
    data = bytearray(
        dict(read("Patches/Plugin presets/Effects/Fruity Parametric EQ 2/Default.fst")[1])[213]
    )

    def param(i, v):
        struct.pack_into("<i", data, i * 4, round(v))

    def point(i, f, g, bw):
        assert 20 <= f <= 20000 and -18 <= g <= 18 and 0 <= bw <= 1
        param(1 + i, 100 * g)
        param(8 + i, 65536 * (math.log10(f / 20)) / 3)
        param(15 + i, 65536 * bw)

    point(0, cut, low, 0.62)
    point(6, cut, high, 0.62)
    for i, (f, g, bw) in enumerate(peaks):
        point(i + 1, f, g, bw)
    return [
        (201, "Fruity Parametric EQ 2"),
        (212, struct.pack("<13i", mix, slot, 2, 0, 320, 0, 0, 0, 0, 10, 90, 0, 0)),
        (155, 0),
        (128, 0x69BBAA),
        (41, 0),
        (213, bytes(data)),
    ]


def effects(file, tracks):
    data = file.read_bytes()
    out = []
    mix = -1
    for e, d in parse(data):
        if e == 42:
            mix += 1
        if e == 98 and _uint(d) == 1 and 1 <= mix <= len(tracks):
            eq = tracks[mix - 1].get("eq", {})
            if eq:
                out += fx2(mix, 1, **eq)
        if e == 225:
            a = []
            for c, id, v in struct.iter_unpack("<IIi", d):
                m = (id >> 22) & 63
                if (id & 0xFFFF) == 0x1FC0 and 1 <= m <= len(tracks):
                    v = tracks[m - 1].get("mixer", 12800)
                a.append(struct.pack("<IIi", c, id, v))
            d = b"".join(a)
        out.append((e, d))
    body = b"".join(_event(*row) for row in out)
    file.write_bytes(data[:18] + struct.pack("<I", len(body)) + body)
