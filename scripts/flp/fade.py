"""Append editable mixer automation to a freshly built FL project."""

import math
import struct
from pathlib import Path

from curves import fade_at, fader_value, gain_at

from .live import parse
from .makeflp import _color, _event, _uint, _waveclip, _wide
from .tempo import times

MASTER = 0x70001FC0


def automate(infile, outfile, tempo_map, parts, fade=None, shape=None):
    data = Path(infile).read_bytes()
    ev = list(parse(data))
    ppq = _uint(data[12:14])
    count = _uint(data[10:12])
    tick, _ = times(tempo_map, ppq)
    start = next(i for i, (n, d) in enumerate(ev) if n == 64 and _uint(d) == count - 1)
    arr = next(i for i, (n, _) in enumerate(ev) if n == 99)
    template = ev[start:arr]
    tc = dict(template)
    assert tc[21] == b"\x05" and tc[203] == _wide("Tempo")
    clips = next(d for n, d in ev if n == 233)
    assert len(clips) % 80 == 0
    end = max(
        _uint(clips[q : q + 4]) + _uint(clips[q + 8 : q + 12]) for q in range(0, len(clips), 80)
    )
    lane = 500 - min(_uint(clips[q + 12 : q + 14]) for q in range(0, len(clips), 80))
    init, links, extra, cues, labels = [], [], [], [], {}

    def add(target, name, color, control):
        index = len(links)
        channel = count + index
        assert min(control) == 0 and max(control) <= end
        control[end] = control[max(control)]
        records = []
        prev = 0
        for at, val in sorted(control.items()):
            if not 0 <= val <= 1 + 1e-10:
                raise ValueError(f"{name} exceeds FL fader range. Lower mixer or gain_db.")
            records.append(
                struct.pack(
                    "<ddfI", (at - prev) / ppq, min(1, val), 0, 0x02000000 if records else 0
                )
            )
            prev = at
        curve = tc[234][:17] + struct.pack("<I", len(records)) + b"".join(records) + tc[234][-112:]
        init.append(struct.pack("<III", 0, target, round(control[0] * 16000)))
        links.append((227, struct.pack("<HHIIII", 0, channel, 0, target, 8, 469)))
        labels[lane + index + 1] = (name, color)
        cues.append(_waveclip(lane + index, channel, end, 20001 + index))
        for n, d in template:
            if n == 64:
                d = channel
            elif n == 203:
                d = name
            elif n == 128:
                d = color
            elif n == 234:
                d = curve
            elif n == 219:
                d = struct.pack("<2I", 0, 12800) + d[8:]
            extra.append((n, d))

    if fade:
        a, b = fade
        assert 0 <= tick(a) < tick(b) <= end
        knots = [t for t, _ in tempo_map if a < t < b] + [
            a + (b - a) * i / 80 for i in range(1, 80)
        ]
        ctrl = {
            tick(t): 0.8 * math.log1p(10 * fade_at(t, fade, shape)) / math.log(11) for t in knots
        }
        ctrl.update({0: 0.8, tick(a): 0.8, tick(b): 0.0})
        add(MASTER, "Master fade", _color("bd9070"), ctrl)
    for i, part in enumerate(parts):
        if not part.get("gain_db"):
            continue
        pts = [tuple(row) for row in part["gain_db"]]
        knots = {0.0, *[t for t, _ in pts], *[t for t, _ in tempo_map]}
        ctl = {tick(t): fader_value(part["mixer"], gain_at(pts, t)) for t in sorted(knots)}
        add(
            MASTER + ((i + 1) << 22),
            part["name"] + " gain",
            _color(part.get("color", "70b2a6")),
            ctl,
        )
    out = []
    mark = None
    assert [_uint(d[8:12]) for n, d in ev if n == 227] == [0x40000005]
    for pos, (n, d) in enumerate(ev):
        if pos == arr:
            out.extend(extra)
        if n == 216:
            d += b"".join(init)
        if n == 227:
            out.append((n, d))
            out.extend(links)
            continue
        if n == 233:
            d = b"".join(
                sorted(
                    [d[q : q + 80] for q in range(0, len(d), 80)] + cues,
                    key=lambda c: (_uint(c[:4]), -_uint(c[12:14])),
                )
            )
        if n == 238 and _uint(d[:4]) in labels:
            mark, col = labels.pop(_uint(d[:4]))
            d = d[:4] + col + d[8:]
        if n == 43 and mark:
            out.extend([(43, 1), (239, mark)])
            mark = None
            continue
        out.append((n, d))
    assert not labels and not mark
    body = b"".join(_event(*item) for item in out)
    dest = Path(outfile)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as f:
        f.write(
            data[:10]
            + struct.pack("<H", count + len(links))
            + data[12:18]
            + struct.pack("<I", len(body))
            + body
        )
    return dest


def add_fade(infile, outfile, tempo_map, start, stop):
    return automate(infile, outfile, tempo_map, [], (start, stop))
