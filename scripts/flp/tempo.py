import bisect
import struct


def times(tempo_map, ppq):
    """Piecewise-constant BPM automation, in seconds. Preserve cumulative phase when quantizing."""
    pairs = sorted((float(t), round(float(b), 3)) for t, b in tempo_map)
    assert pairs[0][0] == 0 and all(4 <= b <= 1000 for _, b in pairs)
    ats = []
    beats = []
    bpms = []
    total = 0
    for i, (t, b) in enumerate(pairs):
        if i:
            assert t > pairs[i - 1][0]
            total += (t - pairs[i - 1][0]) * pairs[i - 1][1] / 60
        ats.append(t)
        beats.append(total)
        bpms.append(b)

    def tick(t):
        t = max(0, float(t))
        j = bisect.bisect_right(ats, t) - 1
        return round((beats[j] + (t - ats[j]) * bpms[j] / 60) * ppq)

    return tick, [(round(q * ppq), b) for q, b in zip(beats, bpms)]


def tempo_state(points, end, ppq):
    assert all(60 <= b <= 180 for _, b in points), (
        "FL tempo automation supports 60 to 180 BPM in this writer"
    )
    # FL 24 envelope data. Paired nodes give exact stepped changes.
    head = bytes.fromhex("0100000040000000000400000003000000")
    tail = bytes.fromhex(
        "01000000ffffffffffffffffffffffffffffffff800000008000000000000000800000000500000003000000010000000000000000000000000000000000f03f00000000000000000100000000000000fffffffffffffffffffffffffbb2000000000000000000000000000000000000"
    )
    assert len(head) == 17 and len(tail) == 112
    events = []

    def node(q, v):
        events.append(
            struct.pack("<ddfI", q / ppq, (v - 60) / 120, 0, 0x02000000 if events else 0)
        )

    prev, val = points[0]
    node(0, val)
    for pos, bpm in points[1:]:
        if pos >= end:
            break
        if bpm != val:
            node(pos - prev, val)
            node(0, bpm)
            prev, val = pos, bpm
    node(end - prev, val)
    return head + struct.pack("<I", len(events)) + b"".join(events) + tail


def tempo_channel(chan, points, end, ppq):
    out = []
    for e, d in chan:
        if e == 21:
            d = 5
        if e == 104:
            d = 0
        if e == 219:
            d = struct.pack("<II", 1250, 4250) + d[8:]
        if e == 221:
            d = struct.pack("<I", 1) + d[4:]
        if e == 215:
            d = d[:11] + b"\0" + d[12:]
        if e == 143:
            d = 3
        if e == 196:
            continue
        out.append((e, d))
        if e == 145:
            out.append((234, tempo_state(points, end, ppq)))
    return out


def tempo_init(bpm):
    return struct.pack("<III", 0, 0x40000005, round(bpm * 1000))


def tempo_link(ch):
    return struct.pack("<HHIIII", 0, ch, 0, 0x40000005, 8, 469)
