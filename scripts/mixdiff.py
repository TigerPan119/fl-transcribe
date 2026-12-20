"""Read-only comparison for two revisions of a simple fl-transcribe arrangement."""

import argparse
import json
import struct
from collections import Counter
from pathlib import Path

from flp.live import parse
from flp.makeflp import _uint
from score import require


def snapshot(path):
    raw = Path(path).read_bytes()
    chans, patterns, faders, playlists = {}, {}, {}, []
    col = pat = None
    for k, d in parse(raw):
        if k == 64:
            col = chans.setdefault(_uint(d), {})
        if k == 99:
            col = None
        if col is not None and k in (21, 104, 203, 219):
            col[k] = d
        if k == 65:
            pat = _uint(d)
        if k == 224 and pat is not None:
            require(len(d) % 24 == 0 and pat not in patterns, "Unsupported pattern encoding")
            patterns[pat] = list(struct.iter_unpack("<IHHIHH8B", d))
        if k == 233:
            playlists.append(d)
        if k == 225:
            faders.update((key, val) for _, key, val in struct.iter_unpack("<IIi", d))
    require(len(playlists) == 1 and playlists[0], "Expected one nonempty arrangement")
    clips = playlists[0]
    widths = [
        n
        for n in (80, 88)
        if len(clips) % n == 0
        and all(_uint(clips[j + 4 : j + 6]) == 20480 for j in range(0, len(clips), n))
    ]
    require(len(widths) == 1, "Unexpected FL playlist layout")
    settings, notes = {}, Counter()
    for i, t in chans.items():
        if t.get(21) == b"\x05":
            continue
        require(
            t.get(21) == b"\x02" and all(k in t for k in (104, 203, 219)), "Expected AU channels"
        )
        pan, level, pitch = struct.unpack_from("<IIi", t[219])
        insert = _uint(t[104])
        key = 0x70001FC0 + (insert << 22)
        require(key in faders, "Unknown mixer layout")
        settings[i] = dict(
            name=t[203].decode("utf-16le").rstrip("\0"),
            insert=insert,
            level=level,
            pan=pan,
            fl_pitch=pitch,
            mixer=faders[key],
        )
    for j in range(0, len(clips), widths[0]):
        start, base, cid, length = struct.unpack_from("<IHHI", clips, j)
        left, right = struct.unpack_from("<II", clips, j + 24)
        if cid <= base:
            require(chans.get(cid, {}).get(21) == b"\x05", "Unexpected non-pattern clip")
            continue
        require(
            cid - base in patterns and (left, right) == (0, length),
            "Unsupported trimmed or empty clip",
        )
        for at, _, i, dur, p, _, fine, _, _, _, pan, v, _, _ in patterns[cid - base]:
            require(i in settings and at < length, "Unknown channel or clip")
            notes[i, start + at, p, v, dur, pan, fine] += 1
    require(notes and settings, "No supported performance data")
    return _uint(raw[12:14]), settings, notes


def compare(a, b):
    ppq, left, x = snapshot(a)
    grid, right, y = snapshot(b)
    require(
        ppq == grid and left.keys() == right.keys(),
        "Track count, order or PPQ changed. Inspect manually.",
    )
    edits = []
    for i, t in left.items():
        require(t["name"] == right[i]["name"], "Channel order or names changed. Inspect manually.")
        diff = {k: [v, right[i][k]] for k, v in t.items() if right[i][k] != v}
        if diff:
            edits.append(dict(index=i + 1, name=t["name"], changes=diff))
    return dict(
        ppq=ppq,
        notes=[sum(x.values()), sum(y.values())],
        removed=sum((x - y).values()),
        added=sum((y - x).values()),
        mix=edits,
        scope="Pattern notes and basic channel/insert levels only. Inspect FX, tempo, automation, mute and plugin state separately.",
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("saved", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.previous, args.saved), ensure_ascii=False, indent=2))
