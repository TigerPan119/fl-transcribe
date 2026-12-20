---
name: fl-transcribe
description: Transcribe a music recording into editable multitrack MIDI, or revise an existing MIDI or FL Studio arrangement. Use for musical ear transcription, tempo mapping, instrument matching, performance programming, and checking rendered parts. Optional FLP creation targets FL Studio 2026 on macOS with local AudioUnits. Excludes speech transcription and sheet layout.
---

# FL Transcribe

Deliver the musical parts the user asked for. Default to editable Type 1 MIDI with named parts. If the user wants a playable FL Studio session and a suitable host is available, also build a new FLP and a WAV bounced from it. Respect narrower requests.

## Establish the reference

- Identify the exact recording, edit, pickup, meter, key, form and ending. Alternate arrangements of the same piece can differ significantly. Resolve consequential ambiguity with the user.
- Keep source recordings on the user's machine. Use them for listening, measurement and comparison. Rebuild the performance with notes and local instruments. Keep reference clips, extracted stems, isolated notes and tails out of the deliverables.
- On a revision, check the user's latest save before relying on an earlier score. Preserve edits, keep working sessions untouched and use new output names. See [Revision and listening checks](references/revision.md).
- Resolve the directory containing this file as the skill root. The commands in the references run from that root. Use an absolute, fresh task directory for outputs when the installation is read-only. Use the Python executable under the skill root’s .venv if present, or an existing environment with the required packages. Run `python scripts/doctor.py` for a local check. Keep assertions enabled.

## Transcribe

1. Listen to the full form and several difficult short passages. Check the first audible attack separately from the first downbeat. Establish one time origin and one tempo map for all parts.
2. Use [Analysis and score format](references/transcription.md) to collect evidence. Derive the beat from musical accents and bass cycles. Test half and double tempo. Compare several loop boundaries before reusing notes.
3. Work from bass and melody to inner voices, chords, percussion, articulations and releases. Check the fundamental against its harmonics, stereo position and decay. Separate primary strokes from shaker subdivisions and pitched drums. Use isolated audio only as evidence. Review draft notes in context.
4. Write a score in sounding pitches and seconds. Keep actual deviations from the grid. Apply instrument-specific key offsets and attack compensation once. Use gain curves for audible phrase contours when appropriate. Specify which passages remain uncertain.
5. Export and read back the MIDI. Supply a concert-pitch copy when keyboard mappings differ and the user would benefit from it. Label drum mappings. More than 16 parts, changes of meter, keyswitches, pedal and pitch bends may need separate exports or host editing.

## Audition and deliver

For FLP tasks read [FL Studio setup](references/fl-studio.md). Start with short phrases, test actual sound and balance the parts in context. A host scan or a successful file write alone cannot establish playback. If FLP export is incompatible, deliver the verified MIDI and state the exact limitation.

Check note counts, sustained notes across sections, unintentional retriggers, silent instruments, dynamics, loop boundaries, master peak and release tails. Compare aligned, level-matched passages with the reference. For revisions offer a comparison made only from the two recreated performances. Follow [Revision and listening checks](references/revision.md) for solo renders and A/B checks.

Report the artifacts, material assumptions, dependencies, known differences and what actually ran. Distinguish a checked score from a rendered and auditioned arrangement.
