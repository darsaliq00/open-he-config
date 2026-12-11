"""Offline checks of the typing layouts (no keyboard needed)."""

import unittest

from app import layouts as L


def settings_with(mapping):
    keys = {i: {"id": k, "fn0": v} for i, (k, v) in enumerate(mapping.items())}
    return {"keys": keys}


class Layouts(unittest.TestCase):
    def test_each_layout_is_a_permutation(self):
        for lid in L.LAYOUTS:
            m = L.mapping(lid)
            self.assertEqual(sorted(m), sorted(m.values()), lid)
            letters = {c for c in m.values() if 0x04 <= c <= 0x1D}
            self.assertEqual(len(letters), 26, lid)

    def test_qwerty_is_identity(self):
        self.assertTrue(all(k == v for k, v in L.mapping("qwerty").items()))

    def test_known_keys(self):
        q, s, e, d = L.CODES["q"], L.CODES["s"], L.CODES["e"], L.CODES["d"]
        self.assertEqual(L.mapping("dvorak")[s], L.CODES["o"])
        self.assertEqual(L.mapping("dvorak")[q], L.CODES["'"])
        self.assertEqual(L.mapping("colemak")[e], L.CODES["f"])
        self.assertEqual(L.mapping("colemak")[d], L.CODES["s"])
        self.assertEqual(L.mapping("colemak_dh")[L.CODES["v"]], L.CODES["d"])
        self.assertEqual(L.mapping("workman")[L.CODES["w"]], L.CODES["d"])

    def test_current(self):
        for lid in L.LAYOUTS:
            self.assertEqual(L.current(settings_with(L.mapping(lid))), lid)
        custom = dict(L.mapping("qwerty"))
        custom[L.CODES["a"]] = 0x29
        self.assertIsNone(L.current(settings_with(custom)))


if __name__ == "__main__":
    unittest.main()
