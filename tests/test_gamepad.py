"""Offline checks of the gamepad mapping (no keyboard or driver needed)."""

import unittest

from app import gamepad as G


def mapper(bindings, conflict="deeper"):
    return G.Mapper({"name": "t", "conflict": conflict, "bindings": bindings})


class Mapping(unittest.TestCase):
    def setUp(self):
        self.a, self.d, self.w = G.slot_of("A"), G.slot_of("D"), G.slot_of("W")

    def test_trigger_follows_depth(self):
        m = mapper([G.binding("W", "RT")])
        axes, _ = m.map({self.w: 0.52})
        self.assertAlmostEqual(axes["RT"], (0.52 - 0.04) / 0.92, places=3)
        self.assertEqual(m.map({self.w: 0.02})[0]["RT"], 0.0)
        self.assertEqual(m.map({self.w: 0.99})[0]["RT"], 1.0)

    def test_button_hysteresis(self):
        m = mapper([G.binding("W", "A")])
        self.assertNotIn("A", m.map({self.w: 0.49})[1])
        self.assertIn("A", m.map({self.w: 0.5})[1])
        self.assertIn("A", m.map({self.w: 0.46})[1])     # stays held just under the threshold
        self.assertNotIn("A", m.map({self.w: 0.43})[1])

    def test_conflicts(self):
        binds = [G.binding("A", "LX-"), G.binding("D", "LX+")]
        depth = {self.a: 0.8, self.d: 0.5}
        self.assertLess(mapper(binds, "deeper").map(depth)[0]["LX"], 0)
        self.assertAlmostEqual(mapper(binds, "cancel").map(depth)[0]["LX"],
                               -(0.8 - 0.04) / 0.92 + (0.5 - 0.04) / 0.92, places=3)
        m = mapper(binds, "last")
        m.map({self.a: 0.8}, now=1.0)
        self.assertGreater(m.map(depth, now=2.0)[0]["LX"], 0)   # D came last

    def test_built_ins_resolve_on_the_board(self):
        for name, prof in G.BUILT_IN.items():
            self.assertEqual(len(G.Mapper(prof).binds), len(prof["bindings"]), name)


if __name__ == "__main__":
    unittest.main()
