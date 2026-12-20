"""Shared score timing for acoustic phrasing, MIDI expression and FL faders."""

import math
from bisect import bisect_right


def fade_at(t, fade, shape):
    if not fade or t <= fade[0]:
        return 1.0
    if t >= fade[1]:
        return 0.0
    x = (t - fade[0]) / (fade[1] - fade[0])
    if shape == "quarter_cosine":
        return math.cos(math.pi * x / 2)
    return (1 + math.cos(math.pi * x)) / 2


def fader_value(mixer, db):
    # Native 12800 is unity. Apply relative gain in amplitude, not in fader units.
    amplitude = math.expm1(math.log(11) * mixer / 12800) * 10 ** (db / 20)
    return math.log1p(amplitude) * 0.8 / math.log(11)


def gain_at(points, t):
    if not points:
        return 0.0
    i = bisect_right(points, (t, math.inf))
    if not i or i == len(points):
        return points[0 if not i else -1][1]
    a, x = points[i - 1]
    b, y = points[i]
    return x + (y - x) * (t - a) / (b - a)


def expression(part, data, tick, duration):
    fade = data.get("fade")
    curve = [tuple(x) for x in part.get("gain_db", [])]
    if not (curve or fade) or not part.get("expression", True):
        return
    peak = max([0.0] + [g for _, g in curve])
    # Include actual knots. Continuous CC11 can only attenuate, so normalize
    # the part's maximum if a phrase rises above its baseline.
    times = {0.0, duration}
    if curve:
        times.update(t for t, _ in curve)
        for (a, x), (b, y) in zip(curve, curve[1:]):
            if x != y:
                times.update(
                    a + i * 0.02 for i in range(1, math.ceil((b - a) / 0.02)) if a + i * 0.02 < b
                )
    if fade:
        a, b = fade
        times.update(a + (b - a) * i / 300 for i in range(300))
        times.add(b)
    cc = {}
    for t in sorted(times):
        amp = 10 ** ((gain_at(curve, t) - peak) / 20) * fade_at(t, fade, data.get("fade_shape"))
        cc[tick(t)] = round(127 * amp)
    last = None
    for pos, value in cc.items():
        if value != last:
            yield pos, value
            last = value
