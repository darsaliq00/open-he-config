"""HID link to the keyboard's config interface, for the standalone config app.

Each process gets its own copy of every input report on Windows, so this can
run next to other apps that read the keyboard: replies are matched by command byte, and
closing it does not send a diagnostic stop.
"""

import threading
import time

import hid

from app import protocol as p
from app.device import find
from app.kbconfig import ReadError

# USB product ids whose owners checked every kind of write: RK M75 HE, RK C87 HE
TESTED_PIDS = {0x160A, 0x1607}
TESTED_PROTOCOL = "1.0.7"

# CMD_INFO orders that act on their own (save, calibrate, reset, switch OS mode); other orders
# only change something when they carry a value (e.g. polling rate, config slot, top dead switch)
ACTION_ORDERS = {2, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 48, 49, 50, 51}


class WriteBlocked(ReadError):
    pass


def board_key(pid: int, protocol: str) -> str:
    """How a board model is written down in the "write_allowed" setting."""
    return f"{pid:04X} {protocol}"


def writes_ok(pid: int, protocol: str, approved: list[str]) -> bool:
    """Tested boards may be written to; any other model only after the user allowed it."""
    return pid in TESTED_PIDS and protocol == TESTED_PROTOCOL or board_key(pid, protocol) in approved


def is_write(report: bytes) -> bool:
    cmd = report[2]
    if cmd in (p.CMD_SYNC, p.CMD_RM6X21):
        return False
    if cmd == p.CMD_INFO:
        order = report[4]
        return order in ACTION_ORDERS or report[1] > 3   # report[1] = payload length
    return report[4] == 1


class Link:
    def __init__(self):
        self.dev = None
        self.pid = None
        self.allow_writes = False  # set once the board is known: see writes_ok
        self.lock = threading.Lock()

    @property
    def connected(self) -> bool:
        return self.dev is not None

    def open(self) -> bool:
        with self.lock:
            if self.dev:
                return True
            hit = find()
            if not hit:
                return False
            path, pid = hit
            if pid != self.pid:
                self.pid, self.allow_writes = pid, False   # permission belongs to one model
            try:
                dev = hid.device()
                dev.open_path(path)
                dev.set_nonblocking(True)
            except OSError:
                return False
            self.dev = dev
            return True

    def close(self):
        with self.lock:
            if self.dev:
                try:
                    self.dev.close()
                except OSError:
                    pass
                self.dev = None

    def _drain(self):
        while self.dev.read(64):
            pass

    def _exchange(self, report: bytes, size: int, timeout: float) -> bytes | None:
        """Send a report, collect `size` bytes of the reply that starts with cmd | 0x80."""
        cmd = report[2] | 0x80
        self._drain()
        self.dev.write([0, *report])
        buf = bytearray()
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            chunk = self.dev.read(64)
            if not chunk:
                time.sleep(0.0005)
                continue
            if not buf and not (chunk[0] == p.HEADER and chunk[2] == cmd):
                continue
            buf.extend(chunk)
            if len(buf) >= size:
                return bytes(buf)
        return None

    def request(self, report: bytes, timeout: float = 0.2) -> bytes | None:
        """Send one config report and return the reply payload (byte 4 on), or None."""
        if not self.allow_writes and is_write(report):
            raise WriteBlocked("writes are off for this keyboard until it has been read and you allow them")
        with self.lock:
            if not self.dev:
                return None
            try:
                reply = self._exchange(report, 64, timeout)
            except OSError:
                self.dev = None
                return None
        return reply[4:] if reply else None

    def diag(self, data_type: int, page: int, timeout: float = 0.15) -> list[int] | None:
        """One page (63 values) of a CMD_RM6X21 data type.

        The reply does not say which page it holds, so a reply that arrives late would be taken for
        the next request's page. After a timeout, wait and drain so a late reply cannot be misfiled.
        """
        with self.lock:
            if not self.dev:
                return None
            try:
                reply = self._exchange(p.req_diag(data_type, page), 192, timeout)
                if reply is None:
                    time.sleep(0.05)
                    self._drain()
            except OSError:
                self.dev = None
                return None
        if not reply or reply[5] != data_type:
            return None
        return p.parse_diag(reply[4:])
