# Listening evidence and score format

Examples run from the skill directory. Use fresh paths for each take. Substitute your own local recording and output paths.

## Collect evidence

```sh
python scripts/analyze.py work/input.wav --output work/evidence.json
python scripts/analyze.py work/input.wav --start 2 --duration 4 --channel right --step 0.04 --window 0.18 --output work/peaks.json
python scripts/analyze.py work/lead.wav --guide --low 140 --high 1300 --output work/draft.json
```

The reader accepts formats supported by the local SoundFile installation. Convert unsupported input to a lossless working WAV. Long recordings can be inspected in regions. Reported times include the source offset. Levels and full-scale counts describe the selected time window across the original channels. Pitch and onset analysis use a 12 kHz signal. Check high percussion and transients in the original audio.

- `pulse_lags_s_strength` and `repeat_lags_s_strength` rank intervals by onset correlation. For a bar in N/D, quarter-note BPM equals 60 × N × 4 / D divided by bar length in seconds. Use `--lag 8.0` with an actual candidate interval to check local drift and similarity at multiple points. Check variations by ear.
- `onsets` includes note releases and noise. `attack_hints` filters likely releases. Lower `--sensitivity` for more candidates. Preserve pickup space. Distinguish a rolled chord from tempo drift.
- `--channel mid|side|left|right` helps separate overlapping parts. Each row of `peaks_time_hz_midi_name_cents_db` gives a window start and peaks in Hz, MIDI key, pitch name, cents and dB. Set `--a4` for different tuning. Use longer windows on bass, shorter ones for turns. Check whether strong peaks share attack and decay with a lower fundamental.
- `--guide` estimates a single line by autocorrelation. Check breath noise, slides, inflections and repeated notes against the audio. Polyphonic mixes need musical judgement or separate local analysis of individual parts. The draft can be edited into a track's notes array.

## Score

[Lantern Steps](../examples/lantern.json) is a complete example. All parts share one clock. The smallest useful score looks like this.

```json
{
  "title": "Pickup",
  "tempo": [[0, 120], [2, 104]],
  "meter": [4, 4],
  "duration": 4,
  "markers": [[0, "A"], [2, "B"]],
  "sections": [2],
  "tracks": [
    {"name": "Lead", "gm": 73, "notes": [[0.25, 67, 81, 0.33], [1.8, 69, 88, 0.7]]}
  ]
}
```

- Provide title, meter, tempo and 1–16 tracks. Tempo is a number or increasing pairs of seconds and quarter-note BPM starting at zero. Meter is fixed. Optional key uses Mido's key signature format. Set duration explicitly to cover all notes, automation and fade. Without it the last release defines the end. Markers label the arrangement. Sections suggest FL pattern cuts.
- Each track needs a unique name and nonempty notes. A note is `[start_seconds, sounding_midi_key, velocity, duration_seconds]`. Middle C is 60. Keys span 0–127, velocities 1–127. End same-key notes before retriggering or put overlapping parts on separate channels. Set channel explicitly from 1–16 when needed. The allocator skips 10 until last, so reserve 10 for a GM drum part.
- `instrument` labels the sound. `transpose` is an integer in semitones added to the sounding pitch for a plugin. If the instrument sounds an octave higher than its input, use −12. Positive `advance_ms` moves note starts earlier, clamped at zero. Add preroll to every track if needed. Avoid applying the same correction twice.
- Use `"gain_db": [[0,-2],[0.32,0],[0.9,-4],[1,0]]` to shape a phrase. Points use seconds and dB relative to the track fader. Use distinct increasing ticks. End values hold. Curves stay on the audible timeline. FL uses editable mixer automation. MIDI approximates the curve with CC11, normalizing positive peaks per part.
- Optional top-level `"fade": [6.7,8]` uses a raised cosine by default. Set `"fade_shape": "quarter_cosine"` for a later drop. FL uses its master fader. MIDI combines expression and fade in one CC11 stream. A track with `"expression": false` omits this MIDI stream and retains its FL curves.

```sh
python scripts/score.py work/score.json --midi work/keys.mid --concert work/sounding.mid
```

The keys file matches the plugin inputs and omits program changes. The concert file removes declared offsets and adds a program change when `gm` is set (zero-based). Hand-edited timestamps and custom percussion mappings stay as entered. A single part can use `--type0`. Otherwise expect a conductor track, named parts, UTF-8 text and 960 ticks per quarter. Check articulation controls separately in the destination instrument.
