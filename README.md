# FL Transcribe

**Turn a recording into editable MIDI parts with a coding agent.** Map the pulse, work out each line by ear, then check the result against the recording. On compatible Macs, you can also build a playable FL Studio project with your own AudioUnits.

[Quick start](#quick-start) · [Score format](references/transcription.md) · [FL Studio](references/fl-studio.md) · [中文入门](README.zh-CN.md) · [MIT](LICENSE)

![Piano roll for Lantern Steps. The reed sustains across the answer while harp and wood block play separate rhythms.](examples/lantern.svg)

*Lantern Steps* is an original eight-second exercise. The note that crosses the four-second boundary is a useful test for clipped phrases.

## What you get

| Task | Output | Requirements |
| --- | --- | --- |
| Inspect a recording | Onsets, spectral peaks, repeat timing and a single-line pitch guide | Python audio dependencies |
| Export a checked score | Type 1 MIDI with named parts, tempo, markers and expression | Python + Mido |
| Match sampled instruments | Separate plugin-key and concert-pitch MIDI | Measured key and timing offsets |
| Build and audition a project | FLP, WAV, sequential solo checks and level-matched A/B excerpts | Local FL Studio 2026 on macOS, compatible template and scanned AudioUnits |

The agent or musician identifies the parts in a dense mix. The analyzer gathers evidence and can estimate one isolated melody. The score writer takes explicit note events. For close results, plan to review the draft and listen to the render.

## Quick start

Use Python 3.9 or later. From a fresh checkout, run the following commands in a shell with a virtual environment. The example needs no DAW, sample libraries or downloaded music.

```sh
git clone https://github.com/TigerPan119/fl-transcribe.git
cd fl-transcribe
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/doctor.py

python examples/demo.py work
python scripts/analyze.py work/lead.wav --guide --low 180 --high 1200 --output work/draft.json
python scripts/score.py examples/lantern.json --midi work/keys.mid --concert work/concert.mid
```

Listen to `work/lantern.wav`, then open `work/concert.mid` in a DAW or GM player. You should see a conductor track and three musical parts with 43 notes. Compare the single-line draft with the 17 reed notes in [the example score](examples/lantern.json). The final command exports that hand-written score. It does not infer the other parts from the draft.

The writers refuse to overwrite existing files. Pick new paths for a second run. In PowerShell, use `py -m venv .venv` and `.venv\Scripts\Activate.ps1` for the environment steps. The portable scripts have been tested on macOS. Windows and Linux remain unverified.

## Use with Codex

For a personal install, clone directly into the user skill directory instead of the ordinary checkout above. If a skill with the same name is already installed, keep it separate and select the intended copy. See [Codex skill locations](https://learn.chatgpt.com/docs/build-skills).

```sh
git clone https://github.com/TigerPan119/fl-transcribe.git "$HOME/.agents/skills/fl-transcribe"
cd "$HOME/.agents/skills/fl-transcribe"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Start a session in your music workspace and try this prompt.

> Use $fl-transcribe on the recording in this folder. Use the Python environment in the skill directory. Keep the pickup and tempo changes. Separate the lead, bass, inner voices and percussion. Give me editable MIDI and flag uncertain bars. Use the recording only as a reference.

For a second pass, try this.

> Compare my latest save with the previous delivery. Keep my mixer edits. Audition the new flute, check its lowest notes, and save a new version. Give me a level-matched comparison of the two renders.

The [skill instructions](SKILL.md) also work as a manual guide to the scripts.

## FL Studio support

The FLP writer is experimental. It checks a specific factory Basic template layout and reads local AU states. Run `python scripts/doctor.py --list-au` to inspect your setup. See [local setup and export](references/fl-studio.md) for preset selection and path overrides. If the template is incompatible, import the MIDI and assign instruments in the DAW.

Only open projects and presets you trust. Keep commercial instruments, preset files and personal recordings out of source control. The scripts run locally. Check how your chosen agent handles attachments before sharing recordings with it.

## Tests and contributions

```sh
python -m unittest discover -s tests -v
```

The portable tests cover pitch tracking, timing, expression, note overlap, MIDI round trips, section boundaries, A/B output and file preservation. FL integration requires a separate local render. See [revision and listening checks](references/revision.md).

For a reproducible issue, include OS, Python version, the command, expected behavior and a minimal original score. For FLP issues include the exact FL version and plugin format. Remove personal paths and private audio before posting.

Released under the [MIT License](LICENSE). Independent project, unaffiliated with Image-Line.
