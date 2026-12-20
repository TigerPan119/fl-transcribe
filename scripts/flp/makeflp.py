"""Write native FL patterns and automation. Source material is never added as clips."""

import struct

from .read import read
from .tempo import tempo_channel, tempo_init, tempo_link, times

PALETTE = [
    "5bbba0",
    "dd9360",
    "749ed6",
    "c48bcc",
    "d0b768",
    "6ebed0",
    "ce7984",
    "8eb570",
    "8b88c7",
    "adb3b5",
]


def _color(v):
    return bytes.fromhex(v.strip("#")) + b"\0"


def _fixed(n, l):
    return int(n).to_bytes(l, "little")


def _uint(d):
    return int.from_bytes(d, "little")


def _wide(s):
    return (str(s) + "\0").encode("utf-16le")


def _var(n):
    b = b""
    while n >= 128:
        b += bytes([128 | (n & 127)])
        n >>= 7
    return b + bytes([n])


def _event(n, d):
    if isinstance(d, str):
        d = _wide(d)
    if not isinstance(d, (bytes, bytearray)):
        d = _fixed(d, 1 << (n // 64))
    if n < 192:
        assert len(d) == 1 << (n // 64)
        return bytes([n]) + d
    return bytes([n]) + _var(len(d)) + d


def _split(items, pos, data):
    return items[:pos] + data + items[pos + len(data) :]


def _note(start, channel, duration, pitch, velocity, pan=64):
    return struct.pack(
        "<IHHIHH8B",
        start,
        0x4000,
        channel,
        duration,
        pitch,
        0,
        120,
        0,
        64,
        0,
        pan,
        min(127, max(1, round(velocity))),
        128,
        128,
    )


def _clip(track, pat, leng, ident, start=0):
    return struct.pack(
        "<IHHIHHHHIIIIIIIIfQdQ",
        start,
        20480,
        20480 + pat,
        leng,
        499 - track,
        0,
        120,
        64,
        0x80806440,
        0,
        leng,
        ident,
        0,
        0,
        0,
        0,
        1,
        0,
        1,
        0,
    )


def _waveclip(track, channel, leng, ident, start=0):
    return struct.pack(
        "<IHHIHHHHIffIIIIIfQdQ",
        start,
        20480,
        channel,
        leng,
        499 - track,
        0,
        120,
        64,
        0x80806440,
        -1.0,
        -1.0,
        ident,
        0,
        0,
        0,
        0,
        1,
        0,
        1,
        0,
    )


def _channel(template, index, track, name, color, group, level=12800, pan=6400, fl_pitch=0):
    out = []
    for e, d in template:
        if e == 64:
            d = index
        elif e == 21:
            d = 0
        elif e == 203:
            d = name
        elif e == 128:
            d = color
        elif e == 41:
            d = 1
        elif e == 0:
            d = 1
        elif e == 104:
            d = track + 1
        elif e == 219:
            d = struct.pack("<IIi", pan, level, fl_pitch) + d[12:]
        elif e == 215:
            d = _split(d, 68, struct.pack("<II", 0, 256))
        elif e == 145:
            d = group
        elif e == 143:
            d = 10
        elif e == 196:
            continue
        out.append((e, d))
    return out


def _reverb(mixer_id, params):
    # Native FL 24 Fruity Reeverb 2 state. Conservative early reflections, short warm tail.
    if params is True:
        params = {}
    if isinstance(params, (float, int)):
        params = {"wet": round(params)}
    cfg = {
        "wet": 70,
        "early": 56,
        "decay": 1.2,
        "predelay": 12,
        "size": 44,
        "dry": 128,
        "hcut": 700,
        "lcut": 170,
        "diffusion": 94,
        "damp": 36,
        "bass": 78,
        "cross": 450,
        "sep": -8,
    }
    assert set(params).issubset(cfg), params
    cfg.update(params)
    assert 0 <= cfg["wet"] <= 128 and 0 <= cfg["early"] <= 128 and 0 <= cfg["dry"] <= 128
    # FL stores decay as tenths of a second.
    vals = [
        10001,
        cfg["hcut"],
        cfg["lcut"],
        cfg["predelay"],
        cfg["size"],
        cfg["diffusion"],
        round(10 * cfg["decay"]),
        cfg["damp"],
        cfg["bass"],
        cfg["cross"],
        cfg["sep"],
        cfg["dry"],
        cfg["early"],
        cfg["wet"],
        684,
        1443,
    ]
    data = struct.pack("<16iH", *map(round, vals), 0)
    wrapper = struct.pack("<13i", mixer_id, 0, 2, 0, 320, 0, 0, 0, 0, 10, 77, 0, 0)
    return [
        (201, "Fruity Reeverb 2"),
        (212, wrapper),
        (155, 0),
        (128, 5656904),
        (41, 0),
        (213, data),
    ]


def _safe_edges(notes, lines):
    # Union strictly overlapping notes. A cut inside a cluster moves to its
    # left edge. Duplicate cuts give empty buckets, even for a multi-bar pedal.
    clusters = []
    for at, _, dur, _, _ in notes:
        if clusters and at < clusters[-1][1]:
            clusters[-1][1] = max(at + dur, clusters[-1][1])
        else:
            clusters.append([at, at + dur])
    j = 0
    for cut in lines:
        while j < len(clusters) and clusters[j][1] <= cut:
            j += 1
        yield min(cut, clusters[j][0]) if j < len(clusters) else cut


def _project(tracks, bpm, meter, markers, ppq, title, sections, duration, tempo_map):
    # Basic has 4 sampler channels, 500 arrangement lanes, a master and 18 clean mixer inserts.
    header, events = read("basic")
    assert events[31][0] == 64 and events[75][0] == 196 and events[211][0] == 99
    assert events[0][1].startswith(b"24.2.99")
    assert (
        1 <= len(tracks) <= 18
        and 10 <= bpm <= 522
        and 1 <= meter[0] <= 32
        and meter[1] in (2, 4, 8, 16)
    )
    assert ppq in (96, 192, 384, 480, 768, 960)
    bar = int(ppq * meter[0] * 4 / meter[1])
    tick = lambda sec: max(0, round(float(sec) * bpm * ppq / 60))
    if tempo_map:
        tick, points = times(tempo_map, ppq)
        bpm = points[0][1]
    colors = [_color(t.get("color", PALETTE[j % len(PALETTE)])) for j, t in enumerate(tracks)]
    channels = []
    pats = []
    clips = []
    groups = ["Parts"]
    payload = []
    patternnames = []
    notesets = []
    maxtick = tick(duration or 0)
    for j, tr in enumerate(tracks):
        channels.append(
            _channel(
                events[31:76],
                j,
                j,
                tr["name"],
                colors[j],
                0,
                int(tr.get("level", 12800)),
                int(tr.get("pan", 6400)),
                tr.get("fl_pitch", 0),
            )
        )
        notes = []
        for start, p, vel, length in tr["notes"]:
            a = tick(start)
            b = max(a + 1, tick(start + length))
            assert 0 <= p <= 127 and 0 < vel <= 127
            maxtick = max(maxtick, b)
            notes.append((a, j, b - a, p, vel))
        assert notes
        notesets.append(sorted(notes))
    last = ((maxtick + bar - 1) // bar) * bar
    lines = sorted({0, last} | {tick(t) for t in sections if 0 < tick(t) < last})
    bounds = [list(_safe_edges(ns, lines)) for ns in notesets]
    for s in range(len(lines) - 1):
        for j, notes in enumerate(notesets):
            tr = tracks[j]
            a, b = bounds[j][s : s + 2]
            bucket = [n for n in notes if a <= n[0] < b]
            assert all(at + dur <= b for at, _, dur, _, _ in bucket)
            if not bucket:
                continue
            pat = len(pats) + 1
            data = b"".join(_note(at - a, idx, dur, p, v) for at, idx, dur, p, v in bucket)
            label = tr["name"] if len(lines) == 2 else f"{tr['name']}  {s + 1:02d}"
            pats.append([(65, pat), (224, data)])
            patternnames.extend(
                [
                    (65, pat),
                    (193, label),
                    (150, colors[j]),
                    (157, 0xFFFFFFFF),
                    (158, 0xFFFFFFFF),
                    (164, 0),
                ]
            )
            clips.append(_clip(j, pat, b - a, pat, a))
    if tempo_map:
        tempo_id = len(channels)
        col = _color("90a5b0")
        colors.append(col)
        groups.append("Automation")
        channels.append(
            tempo_channel(
                _channel(events[31:76], tempo_id, -1, "Tempo", col, len(groups) - 1),
                points,
                last,
                ppq,
            )
        )
        clips.append(_waveclip(len(tracks), tempo_id, last, 20000))
    assert all(len(clip) == 80 for clip in clips)
    for e, d in events[:28]:
        if e == 9:
            d = 1
        elif e == 156:
            d = round(bpm * 1000)
        elif e == 17:
            d = meter[0]
        elif e == 18:
            d = meter[1]
        elif e == 194:
            d = title
        elif e == 231:
            for g in groups:
                payload.append((231, g))
            continue
        elif e == 146:
            d = 0xFFFFFFFF
        elif e == 216 and tempo_map:
            d = tempo_init(bpm)
        payload.append((e, d))
    for p in pats:
        payload.extend(p)
    payload.extend(events[28:31])
    if tempo_map:
        payload.append((227, tempo_link(tempo_id)))
    for j, chan in enumerate(channels):
        payload.extend(chan)
        if j == 0:
            payload.extend(patternnames)
    pending = None
    mix = -1
    for e, d in events[211:]:
        if e == 233:
            payload.append(
                (233, b"".join(sorted(clips, key=lambda c: (_uint(c[:4]), -_uint(c[12:14])))))
            )
            for t, label in sorted(markers):
                payload.extend(
                    [
                        (148, tick(t)),
                        (33, meter[0]),
                        (34, meter[1]),
                        (46, 0),
                        (45, 0),
                        (168, 0),
                        (101, 0),
                        (205, label),
                    ]
                )
            continue
        elif e == 238:
            lane = _uint(d[:4]) - 1
            if lane < len(colors):
                d = _split(d, 4, colors[lane])
                pending = lane
                if lane < len(tracks) and tracks[lane].get("muted", False):
                    d = _split(d, 12, b"\0")
        elif e == 43 and pending is not None:
            payload.extend(
                [(43, 1), (239, tracks[pending]["name"] if pending < len(tracks) else "Tempo")]
            )
            pending = None
            continue
        elif e == 98 and _uint(d) == 0 and 1 <= mix <= len(tracks):
            reverb = tracks[mix - 1].get("reverb")
            if reverb:
                payload.extend(_reverb(mix, reverb))
        elif e == 42:
            mix += 1
            if 1 <= mix <= len(tracks):
                payload.extend([(149, colors[mix - 1]), (42, 1), (204, tracks[mix - 1]["name"])])
                continue
        payload.append((e, d))
    body = b"".join(_event(*ev) for ev in payload)
    result = header[:10] + struct.pack("<HH4sI", len(channels), ppq, b"FLdt", len(body)) + body
    return result
