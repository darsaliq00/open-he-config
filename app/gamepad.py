"""Gamepad mode: key travel becomes a virtual Xbox 360 controller.

Ported from Analog Drive. The keyboard already reports calibrated travel in micrometres, so there is
no calibration step: depth = travel / the deepest travel seen on that key (at least FULL_MM).

Per bound key:
  travel -> depth 0..1 -> dead zones (inner, outer) -> 5-point response curve -> smoothing
         -> a stick direction, a trigger or a button (with hysteresis)
Two keys on opposite directions of one stick axis are settled by the profile's "conflict" rule:
deeper press wins, last pressed wins, or they cancel out.
"""

import copy
import json
import logging
import threading
import time
from pathlib import Path

from . import protocol as p
from .layout import RK_KEYS as KEYS

log = logging.getLogger("openhe.gamepad")

STICK_AXES = ("LX", "LY", "RX", "RY")
TRIGGERS = ("LT", "RT")
BUTTONS = ("A", "B", "X", "Y", "LB", "RB", "BACK", "START", "LS", "RS", "UP", "DOWN", "LEFT", "RIGHT", "GUIDE")
TARGETS = [f"{a}{s}" for a in STICK_AXES for s in "+-"] + list(TRIGGERS) + list(BUTTONS)
TARGET_NAMES = {
    "LX+": "Left stick right", "LX-": "Left stick left", "LY+": "Left stick up", "LY-": "Left stick down",
    "RX+": "Right stick right", "RX-": "Right stick left", "RY+": "Right stick up", "RY-": "Right stick down",
    "LT": "Left trigger", "RT": "Right trigger",
    "A": "A", "B": "B", "X": "X", "Y": "Y", "LB": "Left bumper", "RB": "Right bumper",
    "BACK": "Back / View", "START": "Start / Menu", "LS": "Left stick click", "RS": "Right stick click",
    "UP": "D-pad up", "DOWN": "D-pad down", "LEFT": "D-pad left", "RIGHT": "D-pad right", "GUIDE": "Xbox button",
}
CONFLICTS = {"deeper": "Deeper press wins", "last": "Last pressed wins", "cancel": "Both cancel out"}

FULL_MM = 3.3          # depth 1.0 until a key is seen going deeper
LINEAR = [0, 0.25, 0.5, 0.75, 1]
PAGE_SLOTS = 63


def binding(label: str, target: str, threshold: float = 0.5) -> dict:
    return {"key": label, "target": target, "deadzone": [0.04, 0.04], "curve": list(LINEAR),
            "smooth": 0.0, "threshold": threshold}


BUILT_IN = {
    "Racing": {
        "name": "Racing", "block_keys": True, "conflict": "deeper",
        "bindings": [binding("W", "RT"), binding("S", "LT"), binding("A", "LX-"), binding("D", "LX+"),
                     binding("Space", "A"), binding("R", "RB"), binding("E", "LB")],
    },
    "Xbox Remote Play": {
        "name": "Xbox Remote Play", "block_keys": True, "conflict": "last",
        "bindings": [binding("W", "LY+"), binding("S", "LY-"), binding("A", "LX-"), binding("D", "LX+"),
                     binding("I", "RY+"), binding("K", "RY-"), binding("J", "RX-"), binding("L", "RX+"),
                     binding("Q", "LT"), binding("E", "RT"),
                     *(binding(k, t, 0.35) for k, t in (
                         ("Space", "A"), ("C", "B"), ("R", "X"), ("F", "Y"), ("1", "LB"), ("2", "RB"),
                         ("Shift", "LS"), ("V", "RS"), ("Up", "UP"), ("Down", "DOWN"), ("Left", "LEFT"),
                         ("Right", "RIGHT"), ("Tab", "BACK"), ("Enter", "START"), ("Home", "GUIDE")))],
    },
}


def slot_of(label: str) -> int | None:
    """First key on the board with this label (the left one for Shift, Ctrl and Alt)."""
    return next((s for s in sorted(KEYS) if KEYS[s]["label"] == label), None)


def curve_at(points: list[float], x: float) -> float:
    seg = min(int(x * 4), 3)
    t = x * 4 - seg
    return points[seg] + (points[seg + 1] - points[seg]) * t


class Mapper:
    """Turns key depths into controller state. Pure logic, no I/O."""

    def __init__(self, profile: dict):
        self.profile = profile
        self.binds = []
        for b in profile.get("bindings", []):
            slot = slot_of(b["key"])
            if slot is None or b["target"] not in TARGETS:
                continue
            self.binds.append((slot, b["target"], b["deadzone"][0], b["deadzone"][1], b["curve"],
                               b["smooth"], b["threshold"]))
        self.slots = frozenset(s for s, *_ in self.binds)
        self.pages = tuple(sorted({1 + (s >= PAGE_SLOTS) for s in self.slots})) or (1,)
        self._smoothed = [0.0] * len(self.binds)
        self._latched = [False] * len(self.binds)
        self._pressed_at = [0.0] * len(self.binds)

    def map(self, depth: dict[int, float], now: float | None = None) -> tuple[dict, set]:
        now = time.perf_counter() if now is None else now
        pos, neg = dict.fromkeys(STICK_AXES, 0.0), dict.fromkeys(STICK_AXES, 0.0)
        pos_t, neg_t = dict.fromkeys(STICK_AXES, 0.0), dict.fromkeys(STICK_AXES, 0.0)
        axes = dict.fromkeys((*STICK_AXES, *TRIGGERS), 0.0)
        pressed = set()
        for i, (slot, target, dz_in, dz_out, curve, smooth, threshold) in enumerate(self.binds):
            d = depth.get(slot, 0.0)
            if target in BUTTONS:
                # hysteresis so a key resting near the threshold does not chatter
                self._latched[i] = d >= threshold if not self._latched[i] else d > threshold - 0.06
                if self._latched[i]:
                    pressed.add(target)
                continue
            span = 1.0 - dz_in - dz_out
            x = 0.0 if d <= dz_in else 1.0 if d >= 1.0 - dz_out or span <= 0 else (d - dz_in) / span
            v = curve_at(curve, x)
            if smooth > 0:
                v = self._smoothed[i] * smooth + v * (1 - smooth)
                if v < 0.002:
                    v = 0.0
            self._smoothed[i] = v
            if v > 0.1 and self._pressed_at[i] == 0:
                self._pressed_at[i] = now
            elif v <= 0.1:
                self._pressed_at[i] = 0.0
            if target in TRIGGERS:
                axes[target] = max(axes[target], v)
            else:
                ax, sign = target[:2], target[2]
                bucket, stamp = (pos, pos_t) if sign == "+" else (neg, neg_t)
                bucket[ax] = max(bucket[ax], v)
                stamp[ax] = max(stamp[ax], self._pressed_at[i])
        mode = self.profile.get("conflict", "deeper")
        for ax in STICK_AXES:
            a, b = pos[ax], neg[ax]
            if mode == "cancel" or not (a and b):
                axes[ax] = a - b
            elif mode == "last":
                axes[ax] = a if pos_t[ax] >= neg_t[ax] else -b
            else:
                axes[ax] = a if a >= b else -b
        return axes, pressed


class Profiles:
    """Built-in profiles plus the user's own, saved as JSON files in one folder."""

    def __init__(self, folder: Path):
        self.folder = folder

    def _path(self, name: str) -> Path:
        safe = "".join(c for c in name if c.isalnum() or c in " -_").strip() or "profile"
        return self.folder / f"{safe}.json"

    def names(self) -> list[str]:
        own = sorted(f.stem for f in self.folder.glob("*.json")) if self.folder.exists() else []
        return list(BUILT_IN) + [n for n in own if n not in BUILT_IN]

    def get(self, name: str) -> dict:
        try:
            data = json.loads(self._path(name).read_text(encoding="utf-8"))
            if isinstance(data.get("bindings"), list):
                return data
        except (OSError, ValueError):
            pass
        return copy.deepcopy(BUILT_IN.get(name, BUILT_IN["Racing"]))

    def save(self, profile: dict):
        self.folder.mkdir(parents=True, exist_ok=True)
        self._path(profile["name"]).write_text(json.dumps(profile, indent=2), encoding="utf-8")

    def delete(self, name: str):
        self._path(name).unlink(missing_ok=True)


class Engine:
    """Reads travel through the shared Link and drives the virtual controller on its own thread.

    While it runs, the window shows its travel readings instead of polling the keyboard itself.
    """

    def __init__(self, link, pad, blocker=None):
        self.link, self.pad, self.blocker = link, pad, blocker
        self.lock = threading.Lock()
        self.mapper = Mapper(BUILT_IN["Racing"])
        self.enabled = False
        self.watch = False                  # read both pages (the window shows every key)
        self.travel = [0] * 126             # micrometres, same as the window's own readings
        self.depth: dict[int, float] = {}
        self.bottom: dict[int, float] = {}
        self.axes = dict.fromkeys((*STICK_AXES, *TRIGGERS), 0.0)
        self.pressed: set[str] = set()
        self.rate = 0.0
        self.error: str | None = None
        self.listeners = []
        self._thread = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def set_profile(self, profile: dict):
        with self.lock:
            self.mapper = Mapper(profile)
            self._apply_blocking()

    def set_enabled(self, on: bool) -> bool:
        """Turn the controller on or off. Returns False (with self.error) when it cannot start."""
        if on == self.enabled:
            return True
        if on:
            if not self.pad.open():
                self.error = self.pad.error
                self._notify()
                return False
            self.error = None
            self.enabled = True
            if self.blocker:
                self.blocker.start()
            self._apply_blocking()
            self._thread = threading.Thread(target=self._loop, name="gamepad", daemon=True)
            self._thread.start()
        else:
            self.enabled = False
            if self._thread:
                self._thread.join(timeout=1.0)
            self._thread = None
            if self.blocker:
                self.blocker.blocked = frozenset()
                self.blocker.stop()
            self.pad.send(dict.fromkeys(self.axes, 0.0), set())
            self.pad.close()
            self.axes, self.pressed, self.depth, self.rate = dict.fromkeys(self.axes, 0.0), set(), {}, 0.0
            self.travel = [0] * 126
        log.info("gamepad %s", "on" if on else "off")
        self._notify()
        return True

    def toggle(self):
        self.set_enabled(not self.enabled)

    def _notify(self):
        for fn in list(self.listeners):
            fn()

    def _apply_blocking(self):
        if not self.blocker:
            return
        m = self.mapper
        on = self.enabled and m.profile.get("block_keys", True)
        self.blocker.blocked = frozenset(KEYS[s]["scan"] for s in m.slots if KEYS[s]["scan"]) if on else frozenset()

    def _loop(self):
        cycles, t_rate = 0, time.perf_counter()
        while self.enabled:
            if not self.link.connected and not self.link.open():
                self._neutral()
                time.sleep(1.0)
                continue
            with self.lock:
                mapper = self.mapper
            pages = (1, 2) if self.watch and cycles % 3 == 0 else mapper.pages
            got = False
            for page in pages:
                vals = self.link.diag(p.DIAG_TRAVEL, page)
                if not vals:
                    continue
                got = True
                base = (page - 1) * PAGE_SLOTS
                self.travel[base:base + PAGE_SLOTS] = vals
                for i, um in enumerate(vals):
                    slot = base + i
                    if slot in mapper.slots:
                        mm = um / 1000
                        full = self.bottom.get(slot, FULL_MM)
                        if mm > full:
                            self.bottom[slot] = full = mm
                        self.depth[slot] = min(1.0, max(0.0, mm / full))
            if not got:
                self._neutral()
                time.sleep(0.05)
                continue
            self.axes, self.pressed = mapper.map(self.depth)
            self.pad.send(self.axes, self.pressed)
            cycles += 1
            now = time.perf_counter()
            if now - t_rate >= 0.5:
                self.rate = cycles / (now - t_rate)
                cycles, t_rate = 0, now

    def _neutral(self):
        self.depth = {}
        self.axes, self.pressed = dict.fromkeys(self.axes, 0.0), set()
        self.pad.send(self.axes, self.pressed)
