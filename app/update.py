"""Looks for a newer release on GitHub, at most once a day. It only reads the latest version number:
nothing about the user or keyboard is sent, and nothing is downloaded or installed."""

from __future__ import annotations

import json
import re
import urllib.request

API = "https://api.github.com/repos/darsaliq00/open-he-config/releases/latest"
PAGE = "https://github.com/darsaliq00/open-he-config/releases/latest"
DAY = 24 * 3600


def _parts(version: str) -> tuple[int, ...] | None:
    return tuple(int(x) for x in version.split(".")) if re.fullmatch(r"\d+\.\d+\.\d+", version) else None


def newer(candidate: str, current: str) -> bool:
    a, b = _parts(candidate), _parts(current)
    return a is not None and b is not None and a > b


def due(settings: dict, now: float, current: str) -> bool:
    """Is it time to look? Never for a copy run from source, which has no version."""
    return bool(settings["update_check"]) and _parts(current) is not None \
        and not 0 <= now - settings["update_checked"] < DAY


def latest() -> str:
    """Version of the newest release. Raises OSError or ValueError when it cannot be read."""
    request = urllib.request.Request(API, headers={"User-Agent": "OpenHEConfig",
                                                   "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=10) as reply:
        data = json.loads(reply.read(1_000_000))
    version = str(data.get("tag_name", "")).removeprefix("v")
    if _parts(version) is None:
        raise ValueError("no version in the reply")
    return version
