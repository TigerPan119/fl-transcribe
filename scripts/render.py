"""Render a new, trusted work FLP in its own macOS FL Studio process."""

import argparse
import struct
import subprocess
import time
import wave
from pathlib import Path

from flp.paths import APP


def finished(path, minimum):
    if not path.exists():
        return False
    try:
        with path.open("rb") as f:
            header = f.read(12)
        if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"WAVE":
            return False
        if struct.unpack("<I", header[4:8])[0] + 8 != path.stat().st_size:
            return False
        with wave.open(str(path), "rb") as w:
            if w.getnframes() < w.getframerate() * minimum:
                return False
            w.setpos(w.getnframes() - 1)
            return len(w.readframes(1)) == w.getnchannels() * w.getsampwidth()
    except (wave.Error, EOFError, OSError, struct.error):
        return False


def render(project, minimum, timeout):
    project = project.resolve(strict=True)
    if project.suffix.lower() != ".flp" or not project.is_file() or minimum <= 0 or timeout <= 0:
        raise ValueError("Use a trusted, new .flp with a positive minimum duration and timeout")
    path = project.with_suffix(".wav")
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    if not APP.is_file():
        raise FileNotFoundError("Set FL_APP to your trusted FL Studio 2026 .app bundle on macOS")
    job = subprocess.Popen([str(APP), "-R", "-Ewav", str(project)], cwd=project.parent)
    print("Started private FL render PID", job.pid, flush=True)
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            if finished(path, minimum):
                stamp = path.stat().st_mtime_ns
                time.sleep(1)
                if finished(path, minimum) and path.stat().st_mtime_ns == stamp:
                    print("Finalized", path)
                    return
            if job.poll() is not None:
                raise RuntimeError(f"FL exited with {job.returncode} before a valid WAV was found")
            time.sleep(0.5)
        raise TimeoutError(
            "FL export timed out. Check the FL log and plugin dialogs before retrying"
        )
    finally:
        # Some AU clients leave a completed command-line renderer alive.
        # This Popen handle belongs only to the child launched by this invocation.
        if job.poll() is None:
            try:
                job.wait(timeout=2)
            except subprocess.TimeoutExpired:
                job.terminate()
                try:
                    job.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    print("Check remaining private render process", job.pid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--min-seconds", type=float, required=True)
    parser.add_argument("--timeout", type=float, default=240)
    opts = parser.parse_args()
    render(opts.project, opts.min_seconds, opts.timeout)
