"""
Version management for Body Slider Outfitter.

Reads the application version from core/version.txt, correctly handling
both development (source tree) and PyInstaller-packed (frozen) scenarios.

Public API:
    - get_version() -> str
"""

import os
import sys


def _version_file_path() -> str:
    """
    Return the absolute path to core/version.txt.

    In a PyInstaller-packed executable the data files live under
    sys._MEIPASS, whereas during development they live relative to
    this module's source directory.
    """
    if getattr(sys, "frozen", False):
        # PyInstaller-packed: data files extracted to _MEIPASS
        base = getattr(sys, "_MEIPASS", "")
    else:
        # Development: relative to this module (core/version.py)
        base = os.path.dirname(os.path.abspath(__file__))

    return os.path.join(base, "version.txt")


def get_version() -> str:
    """
    Read and return the application version string from version.txt.

    Returns "0.0.0" if the file cannot be read or is empty.
    """
    path = _version_file_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            v = f.read().strip()
            if v:
                return v
    except Exception:
        pass
    return "0.0.0"
