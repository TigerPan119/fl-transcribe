"""Check dependencies and local FL Studio resources without opening any plugin."""

import argparse
import importlib
import os
import sys

from flp.paths import APP, DATA, DB
from flp.read import read


def check(list_au=False):
    missing = []
    print(f"Python {sys.version.split()[0]} ({sys.platform})")
    for module in ("mido", "numpy", "scipy", "soundfile"):
        try:
            importlib.import_module(module)
            print(f"  {module} ready")
        except (ImportError, OSError) as exc:
            missing.append(module)
            print(f"  {module} unavailable ({exc})")
    print("MIDI export:", "missing mido" if "mido" in missing else "ready")
    print("Audio analysis:", "missing dependencies" if set(missing) - {"mido"} else "ready")
    print("Optional FL Studio integration (experimental)")
    print("  macOS host:", "detected" if sys.platform == "darwin" else "unsupported")
    print("  Renderer:", "found" if APP.is_file() and os.access(APP, os.X_OK) else "unavailable")
    print("  FL data directory:", "found" if DATA.is_dir() else "unavailable")
    template = False
    if __debug__:
        try:
            _, events = read("basic")
            template = events[0][1].startswith(b"24.2.99") and [
                events[i][0] for i in (31, 75, 211)
            ] == [64, 196, 99]
        except (OSError, AssertionError, IndexError, ValueError):
            pass
    print("  Basic template:", "recognized" if template else "missing or incompatible")
    plugins = sorted(p.stem for p in DB.glob("*.fst") if p.is_file())
    print("  Scanned AudioUnit entries:", len(plugins))
    if list_au:
        for name in plugins:
            print("   ", name)
    return int(bool(missing) or sys.version_info < (3, 9) or not __debug__)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--list-au", action="store_true", help="Print local generator names")
    sys.exit(check(p.parse_args().list_au))
