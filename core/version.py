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
        # PyInstaller-packed: collect_data_files("core") places files under _MEIPASS/core/
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            path = os.path.join(meipass, "core", "version.txt")
            if os.path.isfile(path):
                return path
        # Fallback: some PyInstaller configs place data files next to the executable
        exe_dir = os.path.dirname(sys.executable)
        path = os.path.join(exe_dir, "core", "version.txt")
        if os.path.isfile(path):
            return path
        # Last resort: return the _MEIPASS path even if not found (get_version will fallback)
        if meipass:
            return os.path.join(meipass, "core", "version.txt")
        return os.path.join(exe_dir, "core", "version.txt")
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
