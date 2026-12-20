"""Locate local FL data without launching an app or scanning sample libraries."""

import os
from pathlib import Path


def path_from_env(key, fallback):
    return Path(os.getenv(key) or fallback).expanduser().resolve()


def find_app():
    for base in (Path("/Applications"), Path.home() / "Applications"):
        path = base / "FL Studio 2026.app"
        if path.is_dir():
            return path
    return Path("/Applications/FL Studio 2026.app")


BUNDLE = path_from_env("FL_APP", find_app())
APP = BUNDLE / "Contents/MacOS/OsxFL"
DATA = path_from_env("FL_DATA", BUNDLE / "Contents/Resources/FL/Data")
DB = path_from_env(
    "FL_AU_DB",
    Path.home()
    / "Documents/Image-Line/FL Studio/Presets/Plugin database/Installed/Generators/AudioUnit",
)
