"""Generate an original reference and isolated lead for the quick start."""

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf

RATE = 44100


def render(score, out):
    out.mkdir(parents=True, exist_ok=True)
    lead = out / "lead.wav"
    mix = out / "lantern.wav"
    if any(f.exists() or f.is_symlink() for f in (lead, mix)):
        raise FileExistsError("Choose a fresh output directory.")
    audio = np.zeros((round(score["duration"] * RATE), 2))
    rng = np.random.default_rng(5)
    for part, pan in zip(score["tracks"], ([0.79, 0.79], [0.7, 0.93], [0.92, 0.56])):
        for start, pitch, velocity, duration in part["notes"]:
            offset = round(start * RATE)
            t = np.arange(round(duration * RATE)) / RATE
            f = 440 * 2 ** ((pitch - 69) / 12)
            a = 2 * np.pi * f * t
            if part["name"] == "Reed":
                note = np.sin(a) + 0.18 * np.sin(3 * a) + 0.07 * np.sin(5 * a)
                note *= np.minimum(t / 0.019, 1) * (1 - 0.16 * t)
            elif part["name"] == "Pluck":
                note = np.sin(a) + 0.36 * np.sin(2.001 * a) + 0.16 * np.sin(3.003 * a)
                note *= np.exp(-4 * t) * np.minimum(t / 0.002, 1)
            else:
                note = np.sin(a * 1.4) + 0.4 * np.sin(a * 2.6) + 0.24 * rng.standard_normal(t.size)
                note *= np.exp(-49 * t)
            note *= np.clip((duration - t) / 0.043, 0, 1) * velocity / 127
            audio[offset : offset + len(t)] += note[:, None] * pan
        if part["name"] == "Reed":
            with sf.SoundFile(lead, "x", RATE, 1, format="WAV", subtype="PCM_16") as f:
                f.write(audio[:, 0])
    with sf.SoundFile(mix, "x", RATE, 2, format="WAV", subtype="PCM_16") as f:
        f.write(0.84 * audio / np.max(np.abs(audio)))
    print("Wrote", lead, "and", mix)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    score = json.loads(Path(__file__).with_name("lantern.json").read_text(encoding="utf-8"))
    render(score, args.output)
