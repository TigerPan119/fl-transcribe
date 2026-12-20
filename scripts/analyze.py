"""Local onset and pitch evidence. Use --guide only on isolated monophonic lines."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

RATE = 12000
HOP = 120


def key(n):
    return "C C# D Eb E F F# G Ab A Bb B".split()[n % 12] + str(n // 12 - 1)


def read(path, start, duration, channel):
    with sf.SoundFile(path) as f:
        sr = f.samplerate
        size = len(f)
        if not 0 <= start < size / sr:
            raise ValueError("Start outside the audio")
        f.seek(round(start * sr))
        x = f.read(-1 if not duration else round(duration * sr), dtype="float32", always_2d=True)
    if len(x) < 0.13 * sr or not np.isfinite(x).all():
        raise ValueError("Invalid or very short signal")
    peak = float(np.max(abs(x)))
    if peak < 1e-7:
        raise ValueError("Signal is silent")
    stats = dict(
        source_seconds=round(size / sr, 6),
        region_seconds=round(len(x) / sr, 6),
        sample_rate=sr,
        channels=x.shape[1],
        peak_dbfs=round(20 * math.log10(peak), 3),
        full_scale_samples=int(np.sum(abs(x) >= 0.99996)),
        rms_dbfs=round(20 * math.log10(float(x.std())), 3) if x.std() > 0 else None,
    )
    if channel in ("left", "right", "side"):
        if x.shape[1] < 2 and channel != "left":
            raise ValueError("Stereo source required")
        if channel == "side":
            x = (x[:, 0] - x[:, 1]) / 2
        else:
            x = x[:, int(channel == "right")]
    else:
        x = x.mean(1)
    if np.max(abs(x)) < 1e-7:
        raise ValueError("Selected channel is silent")
    g = math.gcd(sr, RATE)
    return signal.resample_poly(x, RATE // g, sr // g), stats


def spectrum(y, lo, hi, reference):
    # Return actual spectral peaks. Harmonics are deliberately not called notes.
    size = RATE
    win = np.hanning(len(y))
    amp = np.abs(np.fft.rfft(win * y, n=size)) * 2 / win.sum()
    idx = signal.find_peaks(amp, distance=7, height=amp.max() * 0.033)[0]
    idx = idx[(idx >= lo) & (idx <= min(hi, RATE // 2 - 1))]
    result = []
    for k in idx[np.argsort(-amp[idx])[:10]]:
        a, b, c = np.log(np.maximum(amp[k - 1 : k + 2], 1.0e-12))
        f = float(k + 0.5 * (a - c) / min(a - 2 * b + c, -1.0e-12))
        midi = 69 + 12 * math.log2(f / reference)
        n = round(midi)
        result.append(
            [round(f, 2), n, key(n), round(100 * (midi - n)), round(20 * math.log10(amp[k]), 1)]
        )
    return result


def fundamental(y, lo, hi, reference):
    # Normalized autocorrelation, choose the earliest credible period.
    y = y - y.mean()
    e = np.r_[0, np.cumsum(y.astype(float) ** 2)]
    if e[-1] < 1e-8:
        return None
    lags = np.arange(max(2, math.floor(RATE / hi)), min(math.ceil(RATE / lo) + 1, len(y) // 2))
    r = signal.correlate(y, y, method="fft")[len(y) - 1 + lags]
    r = 2 * r / np.maximum(e[len(y) - lags] + e[-1] - e[lags], 1e-10)
    idx = signal.find_peaks(r, height=0.67)[0]
    if not len(idx):
        return None
    i = idx[r[idx] >= r[idx].max() * 0.91][0]
    a, b, c = r[i - 1 : i + 2]
    lag = lags[i] + 0.5 * (a - c) / min(a - 2 * b + c, -1.0e-10)
    n = round(69 + 12 * math.log2(RATE / lag / reference))
    if 0 <= n <= 127:
        return n


def guide(x, start, lo, hi, tune, attacks):
    width = 1200
    positions = np.arange(0, len(x), HOP)
    padded = np.pad(x, width // 2)
    levels = np.array([padded[i : i + width].std() for i in positions])
    labels = [
        fundamental(padded[i : i + width], lo, hi, tune) if v > 0.045 * levels.max() else None
        for i, v in zip(positions, levels)
    ]
    # Drop one-frame spikes without quantizing to the beat.
    for i in range(1, len(labels) - 1):
        if labels[i - 1] == labels[i + 1]:
            labels[i] = labels[i - 1]
    notes = []
    first = 0
    for i in range(1, len(labels) + 1):
        if (
            i < len(labels)
            and labels[i] == labels[first]
            and not (
                i in attacks
                and i - first >= 9
                and levels[min(len(levels) - 1, i + 3)] > levels[i - 3] * 1.1
            )
        ):
            continue
        if labels[first] is not None and i - first >= 7:
            v = round(32 + 67 * (levels[first:i].max() / levels.max()) ** 0.5)
            a = first * HOP
            b = min(len(x), i * HOP)
            # Refine boundaries that were broadened by the pitch window.
            mask = np.flatnonzero(abs(x[a:b]) > 0.10 * levels[first:i].max())
            if len(mask):
                a0 = a + int(mask[0])
                b0 = a + int(mask[-1]) + 1
                if b0 - a0 >= 0.05 * RATE:
                    notes.append(
                        [round(start + a0 / RATE, 5), labels[first], v, round((b0 - a0) / RATE, 5)]
                    )
        first = i
    return notes


def analyze(args):
    x, report = read(args.audio, args.start, args.duration, args.channel)
    report.update(offset_seconds=args.start, channel=args.channel, a4=args.a4)
    if args.stats:
        return report
    frames = np.lib.stride_tricks.sliding_window_view(x, 960)[::HOP]
    win = np.hanning(960).astype("f")
    flux = []
    prev = np.zeros(481)
    for i in range(0, len(frames), 512):
        block = abs(np.fft.rfft(frames[i : i + 512] * win, axis=1)) ** 0.55
        flux.extend(np.maximum(0, np.diff(block, axis=0, prepend=prev[None, :])).sum(1))
        prev = block[-1]
    flux = np.asarray(flux)
    peaks = (
        signal.find_peaks(flux, distance=6, prominence=max(1.0e-6, args.sensitivity * flux.std()))[
            0
        ]
        + 4
    )
    report["onsets"] = [round(args.start + int(i) / 100, 5) for i in peaks]
    # Keep raw flux peaks for quiet polyphonic lines, supply attack-only hints separately.
    attacks = []
    if args.start == 0 and np.max(abs(x[: HOP * 3])) > 0.02 * np.max(abs(x)):
        attacks.append(0)
    for n in peaks:
        a = int(n) * HOP
        before = x[max(0, a - 5 * HOP) : max(0, a - HOP)]
        after = x[a + HOP : a + 5 * HOP]
        if len(after) and len(before) and after.std() > 0.8 * before.std():
            attacks.append(int(n))
    report["attack_hints"] = [round(args.start + i / 100, 5) for i in attacks]
    ac = signal.correlate(flux - flux.mean(), flux - flux.mean(), method="fft")[len(flux) - 1 :]
    idx = signal.find_peaks(ac, distance=4)[0]
    if ac[0] > 0:

        def ranked(low, high, step=1):
            choices = idx[(idx >= low) & (idx <= high)]
            ordered = choices[np.argsort(-ac[choices])]
            found = []
            for lag in ordered:
                if ac[lag] <= 0 or any(abs(lag - k) < step for k in found):
                    continue
                found.append(int(lag))
                if len(found) == 6:
                    break
            return [[k / 100, round(float(ac[k] / ac[0]), 4)] for k in found]

        report["pulse_lags_s_strength"] = ranked(24, 165)
        report["repeat_lags_s_strength"] = ranked(500, len(ac) * 0.8, 100)
    if args.lag is not None:
        # Compare distant windows separately to catch pickups and variations.
        L = round(args.lag * RATE)
        margin = round(0.08 * RATE)
        if L <= margin or L + RATE > len(x):
            raise ValueError("Insufficient length for this repeat lag")
        checks = []
        for i in np.linspace(0, len(x) - L - RATE, 9).astype(int):
            a = x[i : i + RATE // 2]
            b = x[i + L - margin : i + L + margin + len(a)]
            evidence = signal.correlate(b, a, mode="valid") / np.sqrt(
                np.maximum(
                    1e-12, signal.fftconvolve(b * b, np.ones(len(a)), mode="valid") * np.dot(a, a)
                )
            )
            k = int(evidence.argmax())
            checks.append(
                [
                    round(args.start + i / RATE, 4),
                    round((L + k - margin) / RATE, 6),
                    round(float(evidence[k]), 3),
                ]
            )
        report["repeat_time_lag_correlation"] = checks
    if args.step:
        width = round(RATE * args.window)
        report["peaks_time_hz_midi_name_cents_db"] = [
            [
                round(args.start + i / RATE, 5),
                spectrum(x[i : i + width], args.low, args.high, args.a4),
            ]
            for i in range(0, len(x) - width + 1, round(args.step * RATE))
        ]
    if args.guide:
        report["draft_notes"] = guide(
            x, args.start, args.low, min(args.high, 2200), args.a4, set(peaks)
        )
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("audio", type=Path)
    ap.add_argument("--channel", choices=["left", "right", "mid", "side"], default="mid")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--guide", action="store_true")
    for name, default in [
        ("start", 0),
        ("duration", None),
        ("lag", None),
        ("step", None),
        ("window", 0.18),
        ("a4", 440),
        ("low", 38),
        ("high", 5000),
        ("sensitivity", 0.9),
    ]:
        ap.add_argument("--" + name, type=float, default=default)
    args = ap.parse_args()
    if not (
        0.025 <= args.window <= 1
        and (args.step is None or args.step >= 0.003)
        and 0 < args.low < args.high < 6000
        and args.a4 > 0
        and (args.duration is None or args.duration > 0)
    ):
        ap.error("Invalid window, step, duration or frequency")
    report = analyze(args)
    if args.output:
        with args.output.open("x", encoding="utf8") as f:
            json.dump(report, f, ensure_ascii=False, allow_nan=False)
        print(
            {k: v if not isinstance(v, list) or len(v) < 7 else len(v) for k, v in report.items()}
        )
    else:
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
