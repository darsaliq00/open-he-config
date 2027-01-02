"""Switch the keyboard's onboard config to match the program in front (a game, say).

Rules map a program's file name (TslGame.exe) to a config 1-4. A program must stay in front for
a moment before the switch, so alt-tabbing past it does not flip the keyboard back and forth.
Windows only: it reads the foreground window's process with user32 / kernel32.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STABLE_TICKS = 2          # the same program in front for this many checks (about 1 s each)
RETRY_TICKS = 10          # checks to wait before trying a failed switch again

if os.name == "nt":
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.GetForegroundWindow.restype = wt.HWND
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    kernel32.OpenProcess.restype = wt.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]


def foreground_exe() -> str | None:
    """File name of the program owning the window in front, e.g. 'TslGame.exe'."""
    if os.name != "nt":
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return exe_of(pid.value)


def exe_of(pid: int) -> str | None:
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
    finally:
        kernel32.CloseHandle(h)
    return None


def windowed_programs() -> list[str]:
    """File names of programs that have a visible window right now (to pick a game from)."""
    if os.name != "nt":
        return []
    names = set()
    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            name = exe_of(pid.value)
            if name:
                names.add(name)
        return True

    user32.EnumWindows(WNDENUMPROC(each), 0)
    return sorted(names, key=str.lower)


class Chooser:
    """Decides which config the keyboard should be on, from the programs seen in front."""

    def __init__(self, rules: list[dict], default: int):
        self.rules = {r["exe"].lower(): int(r["config"]) for r in rules if r.get("exe")}
        self.default = int(default)      # 0 = leave the keyboard as it is when no rule matches
        self._last = None
        self._count = 0
        self.wanted: int | None = None   # config 1-4 last decided on

    def target(self, exe: str | None, own: bool = False) -> int | None:
        """Config the rules ask for while `exe` is in front (None = no change)."""
        if own or exe is None:
            return None                  # this app, the desktop or a locked screen: keep what we have
        return self.rules.get(exe.lower()) or (self.default or None)

    def tick(self, exe: str | None, own: bool = False) -> int | None:
        """Feed one check; returns a config to switch to once the program has stayed in front."""
        if exe != self._last:
            self._last, self._count = exe, 0
        self._count += 1
        if self._count < STABLE_TICKS:
            return None
        want = self.target(exe, own)
        if want is None:
            if exe and not own:
                self.wanted = None       # left to the user from here, so the next game switches again
            return None
        if want == self.wanted:
            return None
        self.wanted = want
        return want

    def failed(self) -> None:
        """The switch did not happen (keyboard unplugged, say): ask for it again after a pause."""
        self.wanted = None
        self._count = STABLE_TICKS - RETRY_TICKS


NO_SOCD = {"cs2.exe": "Counter-Strike 2"}     # games that kick for SOCD
GUARD_TICKS = STABLE_TICKS + 2                # look only after Auto Switch had its turn


class Guard:
    """Says when to look for SOCD on the keyboard: once each time a game that kicks for it comes up."""

    def __init__(self):
        self._last = None
        self._count = 0

    def tick(self, exe: str | None, own: bool = False) -> bool:
        if own or exe is None:
            return False
        if exe != self._last:
            self._last, self._count = exe, 0
        self._count += 1
        return exe.lower() in NO_SOCD and self._count == GUARD_TICKS

    def again(self) -> None:
        """Look once more, after a switch or when the keyboard could not be read."""
        self._count = 0


def safe_config(rules: list[dict], default: int, exe: str, current: int) -> int | None:
    """Config 1-4 to offer instead of `current`: the game's own, else the one for normal use."""
    own = next((int(r["config"]) for r in rules if r["exe"].lower() == exe.lower()), 0)
    return next((c for c in (own, int(default)) if c and c != current), None)
