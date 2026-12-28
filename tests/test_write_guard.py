"""Offline checks that untested boards are never written to without permission (no keyboard needed)."""

import unittest
from types import SimpleNamespace
from unittest import mock

from app import protocol as p
from app.kbconfig import ReadError
from config_app import autoswitchpage, link as L, window

M75, C96 = 0x160A, 0x1610      # tested, not tested


class FakeKeyboard:
    """Answers the few orders a config switch needs, at the HID report level."""

    def __init__(self, pid, protocol=(1, 0, 7), config=0):
        self.pid, self.protocol, self.config = pid, protocol, config
        self.writes = []
        self._out = []

    def write(self, data):
        report = bytes(data[1:])
        if L.is_write(report):
            self.writes.append(report)
        order, value = report[4], 0
        if order == p.ORDER_CONFIG:
            if L.is_write(report):
                self.config = report[5]
            value = self.config
        payload = [order, 0, value]
        if order == p.ORDER_PROTOCOL_VERSION:
            major, minor, patch = self.protocol
            payload = [order, 0, minor << 4 | patch, major]
        reply = bytearray(p.packet(report[2], payload))
        reply[2] |= 0x80
        self._out.append(bytes(reply))

    def read(self, _size):
        return self._out.pop(0) if self._out else []

    def open_path(self, _path): pass
    def set_nonblocking(self, _on): pass
    def close(self): pass


def plugged(keyboard):
    """Patches the HID layer so that `keyboard` (None = nothing) is what is plugged in."""
    patches = (mock.patch.object(L, "find", lambda: (b"path", keyboard.pid) if keyboard else None),
               mock.patch.object(L.hid, "device", lambda: keyboard, create=True),
               mock.patch("app.backup.time.sleep"))
    return patches


class GuardCase(unittest.TestCase):
    def plug(self, keyboard):
        for patch in plugged(keyboard):
            patch.start()
            self.addCleanup(patch.stop)
        return keyboard


class Rules(unittest.TestCase):
    def test_only_the_tested_protocol_of_a_tested_board_is_free(self):
        self.assertTrue(L.writes_ok(M75, "1.0.7", []))
        self.assertFalse(L.writes_ok(M75, "1.0.8", []))
        self.assertFalse(L.writes_ok(C96, "1.0.7", []))

    def test_approval_counts_for_one_model_and_protocol(self):
        approved = [L.board_key(C96, "1.0.7")]
        self.assertTrue(L.writes_ok(C96, "1.0.7", approved))
        self.assertFalse(L.writes_ok(C96, "1.0.8", approved))
        self.assertFalse(L.writes_ok(C96 + 1, "1.0.7", approved))


class LinkGuard(GuardCase):
    def test_a_newly_plugged_board_starts_read_only(self):
        self.plug(FakeKeyboard(M75))
        link = L.Link()
        link.open()
        link.allow_writes = True
        link.close()
        other = self.plug(FakeKeyboard(C96))
        link.open()
        with self.assertRaises(L.WriteBlocked):
            link.request(p.req_set_order(p.ORDER_CONFIG, 1))
        self.assertEqual(other.writes, [])

    def test_the_same_board_keeps_its_permission_after_a_reconnect(self):
        self.plug(FakeKeyboard(M75))
        link = L.Link()
        link.open()
        link.allow_writes = True
        link.close()
        link.open()
        self.assertTrue(link.allow_writes)


class WindowGuard(unittest.TestCase):
    """ConfigWindow._check_tested, run on a stand-in for the window."""

    def setUp(self):
        self.asked = []
        self.answer = False
        self.win = SimpleNamespace(link=L.Link(), app_settings={"write_allowed": []}, refused=set(),
                                   dev_info=mock.Mock(text=lambda: ""), ask=self._ask)
        patch = mock.patch.object(window.appsettings, "save")
        self.saved = patch.start()
        self.addCleanup(patch.stop)

    def _ask(self, text):
        self.asked.append(text)
        return self.answer

    def check(self, pid, protocol="1.0.7"):
        self.win.link.pid = pid
        window.ConfigWindow._check_tested(self.win, {"name": "RK", "protocol": protocol})
        return self.win.link.allow_writes

    def test_refusing_one_board_leaves_a_tested_one_writable(self):
        self.assertFalse(self.check(C96))
        self.assertTrue(self.check(M75))
        self.assertEqual(len(self.asked), 1)

    def test_allowing_one_board_does_not_allow_the_next(self):
        self.answer = True
        self.assertTrue(self.check(C96))
        self.answer = False
        self.assertFalse(self.check(C96 + 1))
        self.assertEqual(len(self.asked), 2)

    def test_each_board_is_asked_about_once(self):
        self.check(C96)
        self.assertFalse(self.check(C96))
        self.assertEqual(len(self.asked), 1)

    def test_only_a_yes_is_remembered(self):
        self.check(C96)
        self.saved.assert_not_called()
        self.answer = True
        self.check(C96 + 1)
        self.assertEqual(self.win.app_settings["write_allowed"], [L.board_key(C96 + 1, "1.0.7")])
        self.saved.assert_called_once_with(self.win.app_settings)


class AutoSwitchGuard(GuardCase):
    def switch(self, config, approved=()):
        return autoswitchpage.switch_keyboard(config, list(approved))

    def test_tested_board_is_switched(self):
        kb = self.plug(FakeKeyboard(M75))
        self.assertTrue(self.switch(2))
        self.assertEqual(kb.config, 1)

    def test_untested_board_is_not_written_to(self):
        kb = self.plug(FakeKeyboard(C96))
        with self.assertRaises(L.WriteBlocked):
            self.switch(2)
        self.assertEqual(kb.writes, [])

    def test_untested_board_is_switched_once_allowed(self):
        kb = self.plug(FakeKeyboard(C96))
        self.assertTrue(self.switch(2, [L.board_key(C96, "1.0.7")]))
        self.assertEqual(kb.config, 1)

    def test_board_already_on_the_config_is_left_alone(self):
        kb = self.plug(FakeKeyboard(M75, config=1))
        self.assertFalse(self.switch(2))
        self.assertEqual(kb.writes, [])

    def test_missing_keyboard_is_an_error(self):
        self.plug(None)
        with self.assertRaises(ReadError):
            self.switch(2)


if __name__ == "__main__":
    unittest.main()
