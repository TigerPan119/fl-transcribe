"""Build and read back a Type 1 MIDI (or a single track Type 0), optionally also a local AudioUnit FLP."""

import argparse
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from curves import expression
from flp.tempo import times

PPQ = 960


def require(ok, why):
    if not ok:
        raise ValueError(why)


def prepare(data, concert=False):
    tracks = data["tracks"]
    require(1 <= len(tracks) <= 16, "Use 1 to 16 separate MIDI parts per file")
    require(len(set(t["name"] for t in tracks)) == len(tracks), "Give each part a distinct name")
    meter = data["meter"]
    require(1 <= meter[0] <= 32 and meter[1] in [2, 4, 8, 16], "Check meter")
    tm = data["tempo"]
    if isinstance(tm, (float, int)):
        tm = [[0, tm]]
    require(
        tm and tm[0][0] == 0 and all(x[0] < y[0] for x, y in zip(tm, tm[1:])),
        "Tempo must start at 0 and increase in time",
    )
    tick, points = times(tm, PPQ)
    require(
        all(x[0] < y[0] for x, y in zip(points, points[1:])), "Tempo entries collide on tick grid"
    )
    used = [t["channel"] for t in tracks if "channel" in t]
    require(
        len(set(used)) == len(used) and all(isinstance(c, int) and 1 <= c <= 16 for c in used),
        "Use unique MIDI channels 1-16",
    )
    available = iter(c for c in [*range(1, 10), *range(11, 17), 10] if c not in used)
    parts = []
    last = 0
    for t in tracks:
        name = t["name"]
        require(name and t["notes"], "Missing name or empty track")
        channel = t["channel"] if "channel" in t else next(available)
        shift = 0 if concert else t.get("transpose", 0)
        early = 0 if concert else t.get("advance_ms", 0) / 1000
        require(isinstance(shift, int), "transpose must be integral")
        notes, ends = [], {}
        for sec, pitch, vel, dur in sorted(t["notes"]):
            require(
                sec >= 0
                and dur > 0
                and isinstance(pitch, int)
                and 0 <= pitch <= 127
                and isinstance(vel, int)
                and 1 <= vel <= 127,
                f"Invalid note in {name} at {sec}",
            )
            pitch += shift
            start = max(0, sec - early)
            require(
                0 <= pitch <= 127 and tick(start + dur) > tick(start),
                f"Check pitch or length in {name} at {sec}",
            )
            require(
                tick(start) >= ends.get(pitch, 0),
                f"Overlapping note {pitch} in {name} at {sec}. Check retrigger or use separate voices",
            )
            ends[pitch] = tick(start + dur)
            notes.append([start, pitch, vel, dur])
            last = max(last, start + dur)
        parts.append(dict(t, channel=channel, notes=notes))
    duration = data.get("duration", last)
    require(
        tick(last) <= tick(duration) and points[-1][0] < tick(duration),
        "A note or tempo change exceeds duration",
    )
    require(
        data.get("fade_shape", "raised_cosine") in ("raised_cosine", "quarter_cosine"),
        "Unknown fade_shape",
    )
    for part in parts:
        if "gain_db" in part:
            pts = part["gain_db"]
            require(
                pts
                and all(
                    0 <= t <= duration and math.isfinite(db) and -120 <= db <= 60 for t, db in pts
                )
                and all(tick(a[0]) < tick(b[0]) for a, b in zip(pts, pts[1:])),
                "Check gain_db seconds, distinct ticks and dB in " + part["name"],
            )
    if "fade" in data:
        a, b = data["fade"]
        require(0 <= a < b <= duration and tick(a) < tick(b) <= tick(duration), "Check fade range")
    for pos in [m[0] for m in data.get("markers", [])] + data.get("sections", []):
        require(0 <= pos < duration, "Position outside arrangement")
    return parts, tm, tick, points, duration


def smf(data, concert=False, type0=False):
    import mido as m

    parts, tm, tick, points, duration = prepare(data, concert)
    song = m.MidiFile(type=1, ticks_per_beat=PPQ, charset="utf8")
    end = tick(duration)

    def emit(track, events):
        prev = 0
        for pos, order, msg in sorted(events, key=lambda x: x[:2]):
            track.append(msg.copy(time=pos - prev))
            prev = pos
        track.append(m.MetaMessage("end_of_track", time=end - prev))

    c = song.add_track(name=data["title"])
    n, d = data["meter"]
    c.append(m.MetaMessage("time_signature", numerator=n, denominator=d))
    if data.get("key"):
        c.append(m.MetaMessage("key_signature", key=data["key"]))
    tempo_events = [
        (q, 0, m.MetaMessage("set_tempo", tempo=round(60000000 / bpm))) for q, bpm in points
    ]
    emit(
        c,
        tempo_events
        + [
            (tick(a), 1, m.MetaMessage("marker", text=label))
            for a, label in data.get("markers", [])
        ],
    )
    for part in parts:
        ch = part["channel"] - 1
        tr = song.add_track(name=part["name"])
        tr.append(
            m.MetaMessage(
                "instrument_name", name=part.get("instrument", part.get("plugin", part["name"]))
            )
        )
        if not concert and part.get("transpose"):
            tr.append(
                m.MetaMessage("text", text="Plugin key offset %+d semitones" % part["transpose"])
            )
        if concert and "gm" in part:
            tr.append(m.Message("program_change", channel=ch, program=part["gm"]))
        events = []
        for a, p, v, d in part["notes"]:
            events.append((tick(a), 2, m.Message("note_on", channel=ch, note=p, velocity=v)))
            events.append((tick(a + d), 1, m.Message("note_off", channel=ch, note=p, velocity=0)))
        for pos, value in expression(part, data, tick, duration):
            events.append(
                (pos, 0, m.Message("control_change", channel=ch, control=11, value=value))
            )
        emit(tr, events)
    if type0:
        require(len(parts) == 1, "Use --type0 only for a single musical part")
        flat = m.merge_tracks(song.tracks)
        flat = m.MidiTrack([msg for msg in flat if msg.type != "track_name"])
        flat.insert(0, m.MetaMessage("track_name", name=parts[0]["name"]))
        song = m.MidiFile(type=0, ticks_per_beat=PPQ, charset="utf8", tracks=[flat])
    raw = io.BytesIO()
    song.save(file=raw)
    raw.seek(0)
    check = m.MidiFile(file=raw, charset="utf8")
    require(
        check.type == song.type
        and len(check.tracks) == len(song.tracks)
        and check.ticks_per_beat == PPQ,
        "Invalid MIDI layout",
    )
    require(
        abs(check.length - duration) < max(0.008, duration * 0.00005), "Unexpected MIDI duration"
    )
    for original, copy in zip(song.tracks, check.tracks):
        require(
            list(original) == list(copy) and sum(x.time for x in copy) == end,
            "MIDI event mismatch",
        )
    print(
        f"Type {song.type} | {len(parts)} parts | {sum(len(t['notes']) for t in parts)} notes | {len(points)} tempi | {check.length:.3f} s"
    )
    return raw.getvalue()


def project(data, root):
    from flp.fade import automate
    from flp.live import build, stored_states, verify
    from flp.mix import effects

    parts, tm, tick, points, duration = prepare(data)
    if not all(60 <= b <= 180 for _, b in tm):
        require(
            len(tm) == 1
            and "fade" not in data
            and not any("gain_db" in t for t in parts)
            and 10 <= tm[0][1] <= 522,
            "FL automation writer covers 60-180 BPM. Keep MIDI and use FL UI for this map",
        )
        auto = None
    else:
        auto = tm
    states = {}
    for part in parts:
        require(
            "plugin" in part and "preset" in part,
            "Select a trusted local AU preset for " + part["name"],
        )
        require(
            not any(k in part for k in ("samples", "stem", "muted", "waveform")),
            "Writer supports live AU instruments only",
        )
        for k, default in [("pan", 6400), ("level", 10000), ("mixer", 12800), ("fl_pitch", 0)]:
            value = part.setdefault(k, default)
            lo, hi = {"mixer": (0, 16000), "fl_pitch": (-1280, 1280)}.get(k, (0, 12800))
            require(
                isinstance(value, int) and lo <= value <= hi, "Check " + k + " on " + part["name"]
            )
        preset = part["preset"]
        if isinstance(preset, dict):
            file = (root / Path(preset["flp"]).expanduser()).resolve(strict=True)
            if file not in states:
                states[file] = stored_states(file)
            slot = preset["slot"]
            require(isinstance(slot, int) and 1 <= slot <= len(states[file]), "Missing AU slot")
            name, state = states[file][slot - 1]
            require(name == part["plugin"], f"Expected {name} at AU slot {slot}")
            part["preset"] = state
        else:
            file = (root / Path(preset).expanduser()).resolve(strict=True)
            require(file.suffix.lower() == ".aupreset", "Expected .aupreset")
            part["preset"] = file
    with TemporaryDirectory() as tmp:
        path = build(
            Path(tmp) / "session.flp",
            parts,
            bpm=tm[0][1],
            meter=data["meter"],
            markers=data.get("markers", []),
            ppq=PPQ,
            title=data["title"],
            sections=data.get("sections", []),
            duration=duration,
            tempo_map=auto,
        )
        effects(path, parts)
        if "fade" in data or any("gain_db" in t for t in parts):
            path = automate(
                path,
                Path(tmp) / "automated.flp",
                tm,
                parts,
                data.get("fade"),
                data.get("fade_shape"),
            )
        verify(path, parts, auto, expect_fade="fade" in data)
        require(
            [s for s, d in stored_states(path)] == [t["plugin"] for t in parts],
            "AU state mismatch",
        )
        return path.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("score", type=Path)
    parser.add_argument("--midi", type=Path, help="MIDI matching the FL piano rolls")
    parser.add_argument("--concert", type=Path, help="Sounding pitch MIDI without plugin offsets")
    parser.add_argument(
        "--flp", type=Path, help="Checked FL Studio 2026 macOS Basic template only"
    )
    parser.add_argument(
        "--type0",
        action="store_true",
        help="Combine one part and tempo events into one MIDI track",
    )
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Use Python without -O")
    data = json.loads(args.score.read_text(encoding="utf8"))
    result = [p for p in (args.midi, args.concert, args.flp) if p]
    require(
        result and len({p.resolve() for p in result}) == len(result), "Specify distinct outputs"
    )
    for path in result:
        if path.exists():
            raise FileExistsError(path)

    def save(dest, payload):
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as f:
            f.write(payload)
        print("Saved", dest)

    if args.midi:
        save(args.midi, smf(data, type0=args.type0))
    if args.concert:
        save(args.concert, smf(data, True, args.type0))
    if args.flp:
        save(args.flp, project(data, args.score.resolve().parent))


if __name__ == "__main__":
    main()
