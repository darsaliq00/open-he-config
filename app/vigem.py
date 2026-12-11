"""Virtual Xbox 360 controller through the ViGEmBus driver.

Talks to ViGEmClient.dll (bundled in vendor/vigem, MIT licence) with ctypes, so the app needs no
Python package that installs the driver on its own. The driver itself is installed by the user from
the bundled ViGEmBusSetup_x64.msi (BSD-3 licence) when the Gamepad page asks for it.
"""

import ctypes
import sys
import time
from ctypes import Structure, c_short, c_ubyte, c_uint, c_ushort, c_void_p
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
VENDOR = ROOT / "vendor" / "vigem"
DRIVER_MSI = VENDOR / "ViGEmBusSetup_x64.msi"

ERROR_NONE = 0x20000000
ERROR_BUS_NOT_FOUND = 0xE0000001

BUTTONS = {
    "UP": 0x0001, "DOWN": 0x0002, "LEFT": 0x0004, "RIGHT": 0x0008,
    "START": 0x0010, "BACK": 0x0020, "LS": 0x0040, "RS": 0x0080,
    "LB": 0x0100, "RB": 0x0200, "GUIDE": 0x0400,
    "A": 0x1000, "B": 0x2000, "X": 0x4000, "Y": 0x8000,
}


class XUSB_REPORT(Structure):
    _fields_ = [("wButtons", c_ushort), ("bLeftTrigger", c_ubyte), ("bRightTrigger", c_ubyte),
                ("sThumbLX", c_short), ("sThumbLY", c_short), ("sThumbRX", c_short), ("sThumbRY", c_short)]


def _load():
    dll = ctypes.CDLL(str(VENDOR / "ViGEmClient.dll"))
    dll.vigem_alloc.restype = c_void_p
    dll.vigem_free.argtypes = (c_void_p,)
    dll.vigem_connect.argtypes = (c_void_p,)
    dll.vigem_connect.restype = c_uint
    dll.vigem_disconnect.argtypes = (c_void_p,)
    dll.vigem_target_x360_alloc.restype = c_void_p
    dll.vigem_target_free.argtypes = (c_void_p,)
    dll.vigem_target_add.argtypes = (c_void_p, c_void_p)
    dll.vigem_target_add.restype = c_uint
    dll.vigem_target_remove.argtypes = (c_void_p, c_void_p)
    dll.vigem_target_remove.restype = c_uint
    dll.vigem_target_is_attached.argtypes = (c_void_p,)
    dll.vigem_target_is_attached.restype = ctypes.c_bool
    dll.vigem_target_x360_update.argtypes = (c_void_p, c_void_p, XUSB_REPORT)
    dll.vigem_target_x360_update.restype = c_uint
    return dll


def _stick(v: float) -> int:
    return max(-32768, min(32767, round(v * 32767)))


def _trigger(v: float) -> int:
    return max(0, min(255, round(v * 255)))


class Pad:
    """One virtual Xbox 360 controller. It plugs in on open() and unplugs on close()."""

    def __init__(self):
        self.error: str | None = None
        self._dll = self._client = self._target = None
        self._last = None

    @property
    def ready(self) -> bool:
        return self._target is not None

    def open(self) -> bool:
        if self._target:
            return True
        try:
            dll = self._dll or _load()
        except OSError as e:
            self.error = f"ViGEmClient.dll could not be loaded: {e}"
            return False
        self._dll = dll
        client = dll.vigem_alloc()
        if not client:
            self.error = "Out of memory"
            return False
        err = dll.vigem_connect(client)
        if err != ERROR_NONE:
            dll.vigem_free(client)
            self.error = ("The ViGEmBus driver is not installed." if err == ERROR_BUS_NOT_FOUND
                          else f"ViGEmBus refused the connection (0x{err:08X}).")
            return False
        target = dll.vigem_target_x360_alloc()
        err = dll.vigem_target_add(client, target)
        if err != ERROR_NONE and not dll.vigem_target_is_attached(target):
            time.sleep(0.3)           # right after another controller unplugs the bus can refuse once
            err = dll.vigem_target_add(client, target)
        if err != ERROR_NONE and not dll.vigem_target_is_attached(target):
            dll.vigem_target_free(target)
            dll.vigem_disconnect(client)
            dll.vigem_free(client)
            self.error = f"The virtual controller could not be plugged in (0x{err:08X})."
            return False
        self._client, self._target, self.error, self._last = client, target, None, None
        return True

    def send(self, axes: dict, pressed: set):
        if not self._target:
            return
        state = (tuple(round(axes[a], 4) for a in ("LX", "LY", "RX", "RY", "LT", "RT")), frozenset(pressed))
        if state == self._last:
            return
        self._last = state
        r = XUSB_REPORT(sum(BUTTONS[b] for b in pressed if b in BUTTONS), _trigger(axes["LT"]),
                        _trigger(axes["RT"]), _stick(axes["LX"]), _stick(axes["LY"]),
                        _stick(axes["RX"]), _stick(axes["RY"]))
        self._dll.vigem_target_x360_update(self._client, self._target, r)

    def close(self):
        if not self._target:
            return
        dll = self._dll
        dll.vigem_target_remove(self._client, self._target)
        dll.vigem_target_free(self._target)
        dll.vigem_disconnect(self._client)
        dll.vigem_free(self._client)
        self._client = self._target = None


def driver_installed() -> bool:
    """True when ViGEmBus answers (checked without plugging in a controller)."""
    try:
        dll = _load()
    except OSError:
        return False
    client = dll.vigem_alloc()
    try:
        err = dll.vigem_connect(client)
        if err == ERROR_NONE:
            dll.vigem_disconnect(client)
        return err == ERROR_NONE
    finally:
        dll.vigem_free(client)


def install_driver() -> bool:
    """Start the bundled driver installer (Windows asks for admin rights). False if it could not start."""
    if not DRIVER_MSI.exists():
        return False
    rc = ctypes.windll.shell32.ShellExecuteW(None, "open", "msiexec.exe", f'/i "{DRIVER_MSI}"', None, 1)
    return rc > 32

