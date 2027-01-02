"""The app's version. build.bat puts it in version.txt inside the build; from source it is "dev"."""

import sys
from pathlib import Path


def _read() -> str:
    try:
        return (Path(getattr(sys, "_MEIPASS", "")) / "version.txt").read_text().strip() or "dev"
    except OSError:
        return "dev"


VERSION = _read() if getattr(sys, "frozen", False) else "dev"
