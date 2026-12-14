"""Offline checks for multi-model RK support: write detection and key map layouts."""

import unittest

from app import keycodes, layout
from app import protocol as p
from config_app.link import is_write


class WriteDetectionTests(unittest.TestCase):
    def test_reads_are_not_writes(self):
        for report in (p.req_sync(), p.req_order(p.ORDER_TOP_DEAD_SWITCH), p.req_order(p.ORDER_POLLING),
                       p.req_order(p.ORDER_CONFIG), p.req_global_travel(), p.req_lighting(),
                       p.req_key_fields([(0x1A, p.LAYOUT_DB0)]), p.req_key_color(0x1A), p.req_diag(2, 1),
                       p.req_key_map(0, 1), p.req_socd(4), p.req_mpt(4), p.req_macro_mode(4)):
            self.assertFalse(is_write(report), report[:8].hex())

    def test_writes_are_writes(self):
        for report in (p.req_set_key_fields([(0x1A, p.LAYOUT_DB0, 1000)]), p.req_set_order(p.ORDER_POLLING, 3),
                       p.req_set_order(p.ORDER_CONFIG, 1), p.req_set_order(p.ORDER_TOP_DEAD_SWITCH, 0),
                       p.req_order(p.ORDER_FACTORY_RESET), p.req_order(p.ORDER_START_CALIBRATION),
                       p.req_set_global_travel(2, 0, 0), p.req_set_key_colors([(4, 1, 2, 3)]),
                       p.req_save_key_colors(), p.req_set_socd(4, 7, 0), p.req_set_mt(4, 5, 6, 200)):
            self.assertTrue(is_write(report), report[:8].hex())


class KeyMapLayoutTests(unittest.TestCase):
    def test_keycodes(self):
        self.assertEqual(keycodes.describe(0x1A), ("W", 0x11, 1))
        self.assertEqual(keycodes.describe(0x2C)[2], 6.25)
        self.assertEqual(keycodes.describe(0x01)[0], "Fn")

    def test_m75_layout_matches_its_key_map(self):
        # the M75 HE's top-right key is Del at slot 13 (as the keyboard reports), there is no slot 14
        self.assertEqual(layout.M75_KEYS[13]["label"], "Del")
        self.assertNotIn(14, layout.M75_KEYS)

    def test_tkl_gets_its_gaps(self):
        rows = layout.rows_from_key_map(tkl_key_map())
        keys = layout.keys_of(rows)
        self.assertEqual(len(keys), 87)
        x = positions(rows)
        for group in (("Prt", "Ins", "Del", "Left"), ("ScrLk", "Home", "End", "Up", "Down"),
                      ("Pause", "PgUp", "PgDn", "Right")):
            self.assertEqual(len({x[name] for name in group}), 1, group)
        self.assertEqual(x["Ins"], 15.25)
        for last in ("F12", "Bksp", "\\", "Enter"):
            self.assertEqual(x[last] + next(k["w"] for k in keys.values() if k["label"] == last), 15, last)

    def test_other_boards_are_packed(self):
        keys = [k for k in tkl_key_map() if k[2] != 0x49]
        self.assertTrue(all(isinstance(k, tuple) for row in layout.rows_from_key_map(keys) for k in row))


def tkl_key_map():
    """An ANSI TKL; the column numbers are made up, only their order matters."""
    rows = [[0x29, *range(0x3A, 0x46), 0x46, 0x47, 0x48],
            [0x35, *range(0x1E, 0x28), 0x2D, 0x2E, 0x2A, 0x49, 0x4A, 0x4B],
            [0x2B, 0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13, 0x2F, 0x30, 0x31, 0x4C, 0x4D, 0x4E],
            [0x39, 0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F, 0x33, 0x34, 0x28],
            [0xE1, 0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10, 0x36, 0x37, 0x38, 0xE5, 0x52],
            [0xE0, 0xE3, 0xE2, 0x2C, 0xE6, 0x01, 0x65, 0xE4, 0x50, 0x51, 0x4F]]
    return [(r, c, code) for r, row in enumerate(rows) for c, code in enumerate(row)]


def positions(rows):
    out = {}
    for row in rows:
        x = 0
        for k in row:
            if isinstance(k, tuple):
                out[k[1]] = x
                x += k[2]
            else:
                x += k
    return out


class LightingLimitTests(unittest.TestCase):
    def test_brightness_and_speed_stop_at_four(self):
        light = p.limit_lighting({"brightness": 5, "speed": 5, "sleep": 10, "mode": 20})
        self.assertEqual(light, {"brightness": 4, "speed": 4, "sleep": 10, "mode": 20})


if __name__ == "__main__":
    unittest.main()
