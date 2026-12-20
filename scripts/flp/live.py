import plistlib
import struct
from pathlib import Path

from .makeflp import _event, _project, _uint, _wide
from .paths import DB
from .read import read


def vst_fst(plugin):
    path = DB / (plugin + ".fst")
    assert path.parent.resolve() == DB.resolve()
    data = dict(read(path)[1])
    assert data[201] == _wide("Fruity Wrapper")
    return data


def parse(data):
    assert data[:4] == b"FLhd" and data[14:18] == b"FLdt"
    assert len(data) == _uint(data[18:22]) + 22
    i = 22
    while i < len(data):
        n = data[i]
        i += 1
        size = 1 << (n // 64)
        if n >= 192:
            size = s = 0
            while True:
                c = data[i]
                i += 1
                size |= (c & 127) << s
                s += 7
                if c < 128:
                    break
        yield n, data[i : i + size]
        i += size
    assert i == len(data)


def au_data(plugin, preset=None):
    fst = vst_fst(plugin)[213]
    if preset is None:
        return fst
    if isinstance(preset, dict):
        preset = plistlib.dumps(preset, fmt=plistlib.FMT_BINARY, sort_keys=False)
    if not isinstance(preset, bytes):
        preset = Path(preset).read_bytes()
    state = plistlib.loads(preset)
    if not preset.startswith(b"bplist00"):
        preset = plistlib.dumps(state, fmt=plistlib.FMT_BINARY, sort_keys=False)
    spec = dict(parts(fst))
    expected = struct.unpack("<4I", spec[52])[:3]
    actual = tuple(int(state[k]) & 0xFFFFFFFF for k in ["manufacturer", "type", "subtype"])
    assert expected == actual, (plugin, expected, actual)
    fields = [
        (1, struct.pack("<iiiii", -1, -1, 12, 0, 0)),
        (2, bytes.fromhex("00a0000000190000008c7d20b4000000000100000000000000")),
        (30, struct.pack("<4I", 0, 1, 0, 0)),
        (32, bytes(12)),
    ]
    fields.extend((k, spec[k]) for k in [50, 51, 52, 54])
    fields.append((53, struct.pack("<IQ", 0, len(preset)) + preset))
    return wrap(struct.pack("<I", 12), fields)


def build(
    outpath,
    tracks,
    bpm=101,
    meter=(3, 4),
    markers=(),
    ppq=384,
    title="Transcription",
    sections=(),
    duration=None,
    tempo_map=None,
):
    out = Path(outpath)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = _project(tracks, bpm, meter, markers, ppq, title, sections, duration, tempo_map)
    result = []
    ci = None
    for e, d in parse(data):
        if e == 231 and _wide("  -  Samples")[:-2] in d:
            continue
        if e == 146:
            d = 0
        if e == 64:
            ci = _uint(d)
        if e == 99:
            ci = None
        if ci is not None and ci < len(tracks):
            t = tracks[ci]
            plug = t["plugin"]
            if e == 21:
                d = 2
            elif e == 201:
                d = "Fruity Wrapper"
            elif e == 212:
                d = struct.pack("<13i", 0, 0, 2, 0, 336, 0, 0, 0, 0, 120, 128, 0, 0)
            elif e == 203:
                d = t["name"]
            elif e == 41:
                result.extend([(41, 1), (213, au_data(plug, t.get("preset")))])
                continue
            elif e == 145:
                d = 0
            elif e == 196:
                continue
        result.append((e, d))
    body = b"".join(_event(*x) for x in result)
    out.write_bytes(data[:18] + struct.pack("<I", len(body)) + body)
    return out


def parts(d):
    assert len(d) >= 4
    i = 4
    while i < len(d):
        key, size = struct.unpack("<IQ", d[i : i + 12])
        i += 12
        yield key, d[i : i + size]
        i += size
    assert i == len(d)


def wrap(version, fields):
    return version + b"".join(struct.pack("<IQ", key, len(value)) + value for key, value in fields)


def verify(path, tracks, tempo_map=None, expect_fade=None):
    from .tempo import times

    h, events = read(Path(path).resolve())
    channels = []
    pats = {}
    clips = []
    assert all(e != 196 for e, d in events)
    has_fade = any(k == 227 and _uint(v[8:12]) == 0x70001FC0 for k, v in events)
    if expect_fade is not None:
        assert has_fade == expect_fade
    curves = [(i, t) for i, t in enumerate(tracks) if t.get("gain_db")]
    offset = len(tracks) + int(bool(tempo_map)) + int(has_fade)
    assert _uint(h[10:12]) == offset + len(curves)
    faders = {key: v for e, d in events if e == 225 for _, key, v in struct.iter_unpack("<IIi", d)}
    links = [(_uint(v[2:4]), _uint(v[8:12])) for k, v in events if k == 227]
    targets = ([0x40000005] if tempo_map else []) + ([0x70001FC0] if has_fade else [])
    targets.extend(0x70001FC0 + ((i + 1) << 22) for i, _ in curves)
    assert links == list(enumerate(targets, len(tracks)))
    for i, (e, d) in enumerate(events):
        if e == 156:
            bpm = _uint(d) / 1000
        if e == 65:
            pat = _uint(d)
        if e == 224:
            pats[pat] = list(struct.iter_unpack("<IHHIHH8B", d))
        if e == 64:
            assert _uint(d) == len(channels)
            j = next(k for k in range(i + 1, len(events)) if events[k][0] in [64, 65, 99])
            channels.append(dict(events[i:j]))
        if e == 233:
            clips = list(struct.iter_unpack("<IHHIHHHHIIIIIIIIfQdQ", d))
    ppq = _uint(h[12:14])
    if tempo_map:
        tick, nodes = times(tempo_map, ppq)
        assert channels[len(tracks)][21] == b"\x05"
        from .tempo import tempo_state

        span = next(length for start, base, cid, length, *_ in clips if cid == len(tracks))
        assert channels[len(tracks)][234] == tempo_state(nodes, span, ppq)
        if has_fade:
            assert channels[len(tracks) + 1][21] == b"\x05" and channels[len(tracks) + 1][
                203
            ] == _wide("Master fade")
            curve = channels[len(tracks) + 1][234]
            pts = list(struct.iter_unpack("<ddfI", curve[21:-112]))
            assert (
                pts[0][1] == 0.8
                and pts[-1][1] == 0
                and all(nxt[1] <= prev[1] for prev, nxt in zip(pts, pts[1:]))
            )
        from curves import fader_value, gain_at

        for j, (i, t) in enumerate(curves):
            ch = channels[offset + j]
            assert ch[21] == b"\x05" and ch[203] == _wide(t["name"] + " gain")
            pts = list(struct.iter_unpack("<ddfI", ch[234][21:-112]))
            assert _uint(ch[234][17:21]) == len(pts)
            loc = 0
            actual = {}
            for delta, val, _, _ in pts:
                loc += round(delta * ppq)
                assert 0 <= val <= 1 and loc not in actual
                actual[loc] = val
            points = [tuple(x) for x in t["gain_db"]]
            goal = {
                tick(a): fader_value(t.get("mixer", 12800), gain_at(points, a))
                for a in sorted({0, *[q for q, _ in points], *[q for q, _ in tempo_map]})
            }
            goal[span] = goal[max(goal)]
            assert goal.keys() == actual.keys() and all(
                abs(v - actual[q]) < 1e-8 for q, v in goal.items()
            )
        assert sorted(
            (cid, start, length) for start, base, cid, length, *_ in clips if cid <= base
        ) == [(cid, 0, span) for cid, _ in links]
    else:
        tick = lambda sec: max(0, round(float(sec) * ppq * bpm / 60))
    rebuilt = [[] for _ in tracks]
    for start, base, cid, length, rev, *rest in clips:
        if cid <= base:
            assert tempo_map and channels[cid][21] == b"\x05"
            continue
        for at, flags, ci, dur, pitch, group, fine, _, release, color, pan, vel, mx, my in pats[
            cid - base
        ]:
            assert 499 - rev == ci and at < length and at + dur <= length
            rebuilt[ci].append((start + at, pitch, vel, dur))
    for i, t in enumerate(tracks):
        ch = channels[i]
        assert ch[201] == _wide("Fruity Wrapper") and ch[203] == _wide(t["name"])
        assert ch[21] == b"\x02" and _uint(ch[104]) == i + 1
        assert struct.unpack("<IIi", ch[219][:12]) == (
            t.get("pan", 6400),
            t.get("level", 12800),
            t.get("fl_pitch", 0),
        )
        assert faders[0x70001FC0 + ((i + 1) << 22)] == t.get("mixer", 12800)
        assert ch[213] == au_data(t["plugin"], t.get("preset"))
        exp = sorted(
            (
                tick(at),
                int(p),
                min(127, max(1, round(v))),
                max(1, tick(float(at) + float(d)) - tick(at)),
            )
            for at, p, v, d, *_ in t["notes"]
        )
        assert sorted(rebuilt[i]) == exp
    print(
        f"{path}: {len(tracks)} AudioUnits, {sum(map(len, rebuilt))} notes, {len(tempo_map or [])} tempo entries, {len(pats)} patterns"
    )
    return channels


def stored_states(file):
    """Extract AudioUnit classInfo plists from original or FL 26 re-saved .flp/.zip. Return [(plugin, dictionary), ...]."""
    import zipfile

    if zipfile.is_zipfile(file):
        with zipfile.ZipFile(file) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".flp")]
            assert len(names) == 1
            data = z.read(names[0])
    else:
        data = Path(file).read_bytes()
    marker = _event(201, "Fruity Wrapper")
    assert data.startswith(b"FLhd")
    pos = 0
    out = []
    while True:
        pos = data.find(marker, pos)
        if pos < 0:
            return out
        pos += len(marker)
        while pos < len(data):
            n = data[pos]
            pos += 1
            if n not in (212, 203, 155, 128, 41, 213):
                break
            size = 1 << (n // 64)
            if n >= 192:
                size = k = 0
                while True:
                    c = data[pos]
                    pos += 1
                    size |= (c & 127) << k
                    k += 7
                    if c < 128:
                        break
            pos += size
            if n == 213:
                fld = dict(parts(data[pos - size : pos]))
                if 53 in fld and fld[53][12:20] == b"bplist00":
                    b = fld[53]
                    assert len(b) - 12 == _uint(b[4:12])
                    out.append((fld[54].decode("utf-8"), plistlib.loads(b[12:])))
                break
