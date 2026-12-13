"""Offline checks of the light and dark themes."""

import unittest

from kbui import theme


def luminance(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Themes(unittest.TestCase):
    def tearDown(self):
        theme.use(False)

    def test_same_colours_defined_in_both(self):
        self.assertEqual(set(theme.LIGHT), set(theme.DARK))

    def test_switching_changes_colours_and_style(self):
        theme.use(False)
        light = theme.STYLE
        theme.use(True)
        self.assertTrue(theme.dark)
        self.assertEqual(theme.CARD, theme.DARK["CARD"])
        self.assertNotEqual(theme.STYLE, light)
        theme.use(False)
        self.assertEqual(theme.STYLE, light)

    def test_dark_text_is_readable(self):
        d = theme.DARK
        for name in ("TEXT", "MUTED", "FAINT", "ACCENT", "DANGER", "OK"):
            self.assertGreaterEqual(contrast(d[name], d["CARD"]), 4.5, name)
        for name in ("LABEL", "VALUE_TOP", "VALUE_PRESS", "VALUE_RELEASE"):
            self.assertGreaterEqual(contrast(d[name], d["CAP_TOP"]), 4.5, name)


if __name__ == "__main__":
    unittest.main()
