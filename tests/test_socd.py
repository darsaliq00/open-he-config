"""Offline checks of the SOCD write against simulated firmwares (no keyboard needed)."""

import unittest
from unittest import mock

from app import backup as B
from app import kbconfig as K
from app import protocol as p

A, D = 0x04, 0x07


def key(kid, raw=0x20):
    return {"id": kid, "mode_raw": raw, "mode": p.parse_mode(raw)}


class Board:
    """Answers the SOCD, key field and protocol requests. The flags are ways a firmware may differ."""

    def __init__(self, report_needs_mark=False, store_needs_mark=False, stale_reads=0, broken=False, silent_reads=0):
        self.report_needs_mark = report_needs_mark    # SOCD reads as zeros until both keys are marked
        self.store_needs_mark = store_needs_mark      # SOCD writes are dropped until both keys are marked
        self.stale_reads = stale_reads                # this many SOCD reads after a write give zeros
        self.silent_reads = silent_reads              # this many SOCD reads get no answer
        self.broken = broken                          # never stores a pair
        self.modes = {A: 0x20, D: 0x10}
        self.pairs = {}
        self.log = []

    def marked(self):
        return all(self.modes[k] & 15 == p.ADV_SOCD for k in (A, D))

    def __call__(self, report):
        cmd, body = report[2], report[4:]
        if cmd == p.CMD_SOCD and body[0] == 1:
            self.log.append("socd")
            if not self.broken and (self.marked() or not self.store_needs_mark):
                self.pairs[body[1]] = bytes(body[1:11])
            return bytes(60)
        if cmd == p.CMD_SOCD:
            if self.silent_reads:
                self.silent_reads -= 1
                return None
            if self.stale_reads:
                self.stale_reads -= 1
                return bytes(60)
            if self.report_needs_mark and not self.marked():
                return bytes(60)
            return (b"\0" + self.pairs.get(body[1], b"")).ljust(60, b"\0")
        if cmd == p.CMD_KEY:
            out = bytearray(b"\0")
            for i in range(1, report[1], 4):
                k = body[i]
                if body[0] == 1:
                    self.log.append("mode")
                    self.modes[k] = body[i + 2]
                out += bytes([k, p.LAYOUT_MODE, self.modes[k], 0])
            return bytes(out).ljust(60, b"\xff")
        if cmd == p.CMD_INFO:
            return bytes([0, 0, 1, 0, 3]).ljust(60, b"\0")
        raise AssertionError(f"unexpected command {cmd:#x}")


class WriteSocd(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(K.time, "sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, board):
        return K.write_socd(board, A, D, 0, mark=[key(A, 0x20), key(D, 0x10)])

    def check_written(self, board):
        got = self.write(board)
        self.assertEqual((got["key1"], got["key2"]), (A, D))
        self.assertEqual(board.modes, {A: 0x28, D: 0x18})
        self.assertIn(A, board.pairs)

    def test_tested_boards_get_the_same_writes_as_before(self):
        board = Board()
        self.check_written(board)
        self.assertEqual(board.log, ["socd", "mode", "mode"])

    def test_pair_reported_only_once_marked(self):
        self.check_written(Board(report_needs_mark=True))

    def test_pair_stored_only_once_marked(self):
        self.check_written(Board(store_needs_mark=True))

    def test_late_read_back(self):
        self.check_written(Board(stale_reads=4))

    def test_unanswered_read_is_retried(self):
        self.check_written(Board(silent_reads=2))

    def test_failure_puts_the_modes_back(self):
        board = Board(broken=True)
        with self.assertRaisesRegex(K.ReadError, "SOCD reads back as .*protocol"):
            self.write(board)
        self.assertEqual(board.modes, {A: 0x20, D: 0x10})

    def test_restore_marks_only_keys_the_backup_has_as_socd(self):
        d = {"key1": A, "key2": D, "mode": p.SOCD_MODES[0], "delay": 0}
        settings = {"keys": {1: key(A), 2: key(D, 0x10)}}
        both = {"keys": {str(A): {"mode_raw": 0x28}, str(D): {"mode_raw": 0x18}}}
        self.assertEqual([k["id"] for k in B.socd_marks(d, both, settings)], [A, D])
        one = {"keys": {str(A): {"mode_raw": 0x28}, str(D): {"mode_raw": 0x10}}}
        self.assertEqual([k["id"] for k in B.socd_marks(d, one, settings)], [A])


if __name__ == "__main__":
    unittest.main()
