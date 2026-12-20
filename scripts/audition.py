"""Build sequential solo checks from a verified FLP, measure them, or pair two renders."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import score
import soundfile as sf
from mixdiff import snapshot
from scipy import signal


def solos(args):
    data = json.loads(args.score.read_text(encoding="utf8"))
    parts, _, _, _, _ = score.prepare(data)
    _, channels, _ = snapshot(args.source)
    score.require(
        len(parts) == len(channels) and args.seconds > 0 and args.gap > 0, "Check parts and window"
    )
    stride = args.seconds + args.gap
    for i, t in enumerate(parts):
        score.require(t["name"] == channels[i]["name"], "Check AU and channel order")
        t.update(
            preset=dict(flp=str(args.source.resolve()), slot=i + 1), transpose=0, advance_ms=0
        )
        t.pop("gain_db", None)
        notes = t["notes"]
        start = notes[0][0]
        t["notes"] = [
            [i * stride + 0.1 + a - start, p, v, min(d, args.seconds - (a - start))]
            for a, p, v, d in notes
            if a - start < args.seconds - 0.001
        ]
    test = dict(
        title="AU audition",
        tracks=parts,
        tempo=120,
        meter=[4, 4],
        duration=stride * len(parts) + 0.1,
    )
    payload = score.project(test, Path.cwd())
    with args.output.open("xb") as f:
        f.write(payload)
    print("Test length in seconds", round(test["duration"], 3))


def db(x):
    return 20 * math.log10(max(1e-10, x))


def levels(args):
    parts = json.loads(args.score.read_text(encoding="utf8"))["tracks"]
    x, s = sf.read(args.wav, always_2d=True)
    stride = args.seconds + args.gap
    score.require(
        args.seconds > 0
        and args.gap > 0
        and len(x) / s >= (len(parts) - 1) * stride + 0.1 + args.seconds,
        "Missing end of solo render or incorrect window",
    )
    for i, t in enumerate(parts):
        start = i * stride + 0.1
        z = x[round(start * s) : round((start + args.seconds) * s)]
        rms = db(np.sqrt(np.mean(z * z)))
        peak = db(abs(z).max())
        pre = x[round(max(0, start - 0.09) * s) : round((start - 0.005) * s)]
        noise = db(np.sqrt(np.mean(pre * pre)))
        flag = "CHECK" if rms < -65 or peak >= -0.01 or rms - noise < 6 else ""
        print(
            f"{start:7.2f}s {t['name']:<22} rms {rms:6.1f} peak {peak:6.1f} pre {noise:6.1f} {flag}"
        )


def excerpt(file, at, length):
    with sf.SoundFile(file) as f:
        rate = f.samplerate
        score.require(
            f.channels in (1, 2)
            and at >= 0
            and length > 0.15
            and round(at * rate) + round(length * rate) <= len(f),
            "Check excerpt range or channels",
        )
        f.seek(round(at * rate))
        x = f.read(round(length * rate), always_2d=True)
    if rate != 48000:
        gcd = math.gcd(rate, 48000)
        x = signal.resample_poly(x, 48000 // gcd, rate // gcd, axis=0)
    if x.shape[1] == 1:
        x = x.repeat(2, axis=1)
    x[:480] *= np.sin(np.linspace(0, np.pi / 2, 480))[:, None] ** 2
    x[-2880:] *= np.cos(np.linspace(0, np.pi / 2, 2880))[:, None] ** 2
    # Relative K-weighted power at 48 kHz, no loudness gating.
    a = signal.lfilter(
        [1.53512486, -2.69169619, 1.19839281], [1, -1.69065929, 0.73248077], x, axis=0
    )
    a = signal.lfilter([1, -2, 1], [1, -1.99004745, 0.99007225], a, axis=0)
    power = np.sqrt(np.mean(a * a))
    score.require(np.isfinite(power) and power > 1e-6, "Silent or invalid excerpt")
    return x, power


def pair(args):
    blocks = []
    frames = 0
    for a, b, d in args.pair:
        takes = [excerpt(f, t, d) for f, t in [(args.before, a), (args.after, b)]]
        target = min(p * min(1, 0.93 / abs(x).max()) for x, p in takes)
        for role, (x, p) in zip(("A", "B"), takes):
            print(f"{frames / 48000:.3f}s {role}  gain {db(target / p):.2f} dB")
            silence = np.zeros((round(48000 * args.pause), 2))
            blocks.extend((x * (target / p), silence))
            frames += len(x) + len(silence)
    with sf.SoundFile(args.output, "x", 48000, 2, format="WAV", subtype="PCM_16") as f:
        for block in blocks:
            f.write(block)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(required=True)
    for func in (solos, levels):
        p = subs.add_parser(func.__name__)
        p.add_argument("score", type=Path)
        p.add_argument("--seconds", type=float, default=2.4)
        p.add_argument("--gap", type=float, default=1.6)
        if func == solos:
            p.add_argument("source", type=Path)
            p.add_argument("output", type=Path)
        else:
            p.add_argument("wav", type=Path)
        p.set_defaults(func=func)
    p = subs.add_parser("ab")
    for name in ("before", "after", "output"):
        p.add_argument(name, type=Path)
    p.add_argument(
        "--pair",
        nargs=3,
        metavar=("START_A", "START_B", "SECONDS"),
        type=float,
        action="append",
        required=True,
    )
    p.add_argument("--pause", type=float, default=0.2)
    p.set_defaults(func=pair)
    opts = parser.parse_args()
    if getattr(opts, "pause", 0) < 0:
        parser.error("Use nonnegative pause")
    opts.func(opts)
