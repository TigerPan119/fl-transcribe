"""Portable tests. No DAW, user presets, network or external recordings."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import mido
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import score
from flp.makeflp import _safe_edges
from flp.tempo import times


def run(*args):
    return subprocess.run(
        [sys.executable, *map(str, args)], capture_output=True, text=True, check=True
    )


def midi(data, **kwargs):
    return mido.MidiFile(file=io.BytesIO(score.smf(data, **kwargs)), charset="utf8")


def notes(track):
    return [m.note for m in track if m.type == "note_on" and m.velocity]


class PublicTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "examples/lantern.json").read_text(encoding="utf8"))

    def test_score(self):
        song = midi(self.data)
        self.assertEqual((song.type, song.ticks_per_beat, len(song.tracks)), (1, 960, 4))
        self.assertAlmostEqual(song.length, 8, places=4)
        self.assertEqual(sum(len(notes(t)) for t in song.tracks), 43)
        for t in song.tracks[1:]:
            self.assertEqual(
                [m.value for m in t if m.type == "control_change" and m.control == 11][-1], 0
            )
        self.assertEqual({e.channel for e in song.tracks[3] if hasattr(e, "channel")}, {9})

    def test_compensation(self):
        self.data["tracks"] = self.data["tracks"][:1]
        self.data["tracks"][0].update(transpose=-12, advance_ms=25, expression=False)
        keys = midi(self.data, type0=True)
        concert = midi(self.data, concert=True, type0=True)
        self.assertEqual(keys.type, 0)
        self.assertEqual([n + 12 for n in notes(keys.tracks[0])], notes(concert.tracks[0]))
        self.assertFalse(any(e.type == "control_change" for e in keys.tracks[0]))

        def first(song):
            total = 0
            for e in song.tracks[0]:
                total += e.time
                if e.type == "note_on":
                    return total

        self.assertEqual(first(concert) - first(keys), 48)

    def test_overlap(self):
        self.data["tracks"][0]["notes"].append([0.3, 71, 50, 0.3])
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            score.prepare(self.data)

    def test_curve_collision(self):
        self.data["tracks"][0]["gain_db"] = [[0, 0], [0.00001, -3]]
        with self.assertRaisesRegex(ValueError, "gain_db"):
            score.prepare(self.data)

    def test_cuts_and_tempo(self):
        group = [(100, 0, 200, 64, 80), (180, 0, 320, 67, 80), (500, 0, 100, 69, 80)]
        self.assertEqual(
            list(_safe_edges(group, [0, 150, 400, 500, 700])), [0, 100, 100, 500, 700]
        )
        tick, _ = times([[0, 120], [1, 90]], 960)
        self.assertEqual(tick(2), 3360)

    def test_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            run(ROOT / "examples/demo.py", out)
            run(
                ROOT / "scripts/analyze.py",
                out / "lead.wav",
                "--guide",
                "--low",
                180,
                "--high",
                1200,
                "--output",
                out / "guide.json",
            )
            draft = json.loads((out / "guide.json").read_text())["draft_notes"]
            self.assertEqual(
                [n[1] for n in draft], [n[1] for n in self.data["tracks"][0]["notes"]]
            )
            ab = out / "compare.wav"
            run(
                ROOT / "scripts/audition.py",
                "ab",
                out / "lead.wav",
                out / "lantern.wav",
                ab,
                "--pair",
                0,
                0,
                1.8,
            )
            x, rate = sf.read(ab)
            self.assertEqual((rate, x.shape), (48000, (192000, 2)))
            self.assertLess(np.max(abs(x)), 1)
            self.assertGreater(x.std(), 0.01)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "existing.mid"
            target.write_bytes(b"keep")
            with self.assertRaises(subprocess.CalledProcessError):
                run(ROOT / "scripts/score.py", ROOT / "examples/lantern.json", "--midi", target)
            self.assertEqual(target.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
