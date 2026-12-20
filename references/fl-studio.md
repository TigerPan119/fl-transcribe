# Optional FL Studio integration

The writer has been exercised with FL Studio 2026 on macOS, the factory Minimal / Basic template and scanned AudioUnit generators. FL project serialization here is experimental and template-specific. Use your own trusted presets and project copies. Avoid projects and presets from untrusted sources. An FLP can contain plugin state, sample locations and local identifiers.

## Check the local installation

```sh
python scripts/doctor.py --list-au
```

The check is read-only. It reports database entries without opening a plugin. It cannot establish instrument activation, license status or audible playback. Keep machine-specific reports local.

| Optional environment variable | Default |
|---|---|
| `FL_APP` | FL Studio 2026.app under /Applications or the user's Applications folder |
| `FL_DATA` | Contents/Resources/FL/Data inside that app |
| `FL_AU_DB` | Documents/Image-Line/FL Studio/Presets/Plugin database/Installed/Generators/AudioUnit under the user's home |

Use absolute paths. Point FL_APP only at a trusted local FL Studio bundle. FL_DATA and FL_AU_DB can override the individual data paths. Avoid overriding compatibility checks. A different template, unsupported plugin format, or Windows installation calls for importing the MIDI in the host and assigning sounds manually.

## Set up each part

Extend each track in the score with an exact scanned AU name and a local preset. The following track is illustrative. Replace both the instrument and preset with ones on the user's system.

```json
{
  "name": "Reed",
  "plugin": "Your AudioUnit name",
  "preset": "presets/reed.aupreset",
  "level": 10500,
  "pan": 6400,
  "mixer": 12000,
  "color": "48ad9c",
  "reverb": {"wet": 32, "early": 26, "decay": 0.8},
  "eq": {"cut": 1200, "low": 0, "high": 1, "peaks": [[650, -1, 0.23]]},
  "notes": [[0.25, 67, 85, 0.36], [0.7, 71, 80, 0.75]]
}
```

Preset paths resolve relative to the JSON. To reuse a trusted AU state, supply `"preset": {"flp": "prior.flp", "slot": 1}`. Count AudioUnits from one in extracted order. This copies only the instrument state. Check that the slot matches the correct instrument, especially when several channels use the same sampler.

```sh
python -c "import sys; sys.path.insert(0,'scripts'); from flp.live import stored_states; print([(i,n) for i,(n,_) in enumerate(stored_states(sys.argv[1]),1)])" work/prior.flp
```

- Level and pan accept 0–12800, with pan centered at 6400. Mixer accepts 0–16000 with unity at 12800. Keep headroom when adding positive gain curves. Optional fl_pitch uses signed raw FL channel units between −1280 and 1280. It affects the FLP only. Use a measured value from that instrument and verify pitch again.
- Reverb uses Fruity Reeverb 2. Wet and early range from 0–128. Decay is in seconds. EQ uses Fruity Parametric EQ 2. Low and high are shelf gains in dB, cut is in Hz. Supply up to five peaks as frequency, gain and bandwidth from 0 to 1. Omit effects unless the arrangement needs them.
- This writer handles tempo automation between 60 and 180 BPM. A single 10–522 BPM tempo also works without fades or gain curves. Overlapping notes move affected pattern cuts back to the beginning of the sounding group. Markers and absolute notes stay in place. Listen across boundaries.

## Export and check

```sh
python scripts/score.py work/score.json --midi work/take.mid --flp work/take.flp
python scripts/render.py work/take.flp --min-seconds 7.9 --timeout 240
python scripts/analyze.py work/take.wav --stats
```

Here 7.9 seconds is a lower bound for an eight-second performance. Choose the bound for the actual score. Render only newly created, inspected projects. The renderer launches its own FL process, writes a sibling WAV and checks its RIFF header and duration. It attempts to close only that process. If a dialog or license prompt intervenes, inspect the host instead of repeatedly launching more processes.

Check actual audio after export. FL can pad the arrangement to a bar boundary. Keep release tails. An FLP relies on locally installed instruments and libraries. A portable handoff should include MIDI, a dependency list and a render when available. Never bundle third-party plugin files, commercial libraries or extracted presets.
