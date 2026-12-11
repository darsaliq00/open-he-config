"""Windows low-level keyboard hook.

Swallows the normal key events of keys that are bound to the virtual pad, so a
game does not see both "W pressed" and "throttle 40%". Also catches the
Ctrl+Alt+J hotkey that toggles the engine. It also tracks which physical keys
are held, blocked or not, for keyboards whose analog stream covers only one key
at a time (AK680 V2).
"""

import ctypes
import ctypes.wintypes as wt
import threading

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
WM_KEYUP, WM_SYSKEYUP = 0x0101, 0x0105
WM_QUIT = 0x0012
WM_TIMER = 0x0113
REHOOK_MS = 2000
MAPVK_VSC_TO_VK_EX = 3
LLKHF_EXTENDED = 0x01
LLKHF_INJECTED = 0x10
VK_J, VK_CONTROL, VK_MENU = 0x4A, 0x11, 0x12


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_size_t
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
user32.MapVirtualKeyW.restype = wt.UINT
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
kernel32.GetModuleHandleW.restype = wt.HMODULE


class KeyBlocker:
    def __init__(self, on_hotkey):
        self._blocked: frozenset[int] = frozenset()  # scan codes, 0xE0 prefix for extended
        self._blocked_vk: frozenset[int] = frozenset()
        self.on_hotkey = on_hotkey
        self.down: set[int] = set()  # scan codes held right now (same format as blocked)
        self._proc = HOOKPROC(self._callback)  # keep a reference or it gets collected
        self._hook = None
        self._thread_id = None

    @property
    def blocked(self) -> frozenset[int]:
        return self._blocked

    @blocked.setter
    def blocked(self, scans: frozenset[int]):
        # also match by virtual-key code, in case a key arrives with an unexpected scan code
        self._blocked_vk = frozenset(v for v in (user32.MapVirtualKeyW(s, MAPVK_VSC_TO_VK_EX) for s in scans) if v)
        self._blocked = frozenset(scans)

    def start(self):
        threading.Thread(target=self._run, name="key-hook", daemon=True).start()

    def stop(self):
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

    def _callback(self, code, wparam, lparam):
        if code == 0:
            k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if not k.flags & LLKHF_INJECTED:
                if (wparam in (WM_KEYDOWN, WM_SYSKEYDOWN) and k.vkCode == VK_J
                        and user32.GetAsyncKeyState(VK_CONTROL) < 0 and user32.GetAsyncKeyState(VK_MENU) < 0):
                    self.on_hotkey()
                    return 1
                scan = k.scanCode | (0xE000 if k.flags & LLKHF_EXTENDED else 0)
                if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    self.down.add(scan)
                elif wparam in (WM_KEYUP, WM_SYSKEYUP):
                    self.down.discard(scan)
                if scan in self._blocked or k.vkCode in self._blocked_vk:
                    return 1
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _install(self):
        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)

    def _run(self):
        self._thread_id = kernel32.GetCurrentThreadId()
        self._install()
        # Windows silently drops a low-level hook whose callback is ever too slow (easy for
        # Python while the app is busy), so re-install it on a timer to self-heal.
        user32.SetTimer(None, 0, REHOOK_MS, None)
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_TIMER:
                self._install()
        user32.UnhookWindowsHookEx(self._hook)
