"""Offline checks of the game setups, key bind reader, SOCD guard, config names and update check."""

import unittest
from unittest import mock

from app import autoswitch as A
from app import backup as B
from app import games as G
from app import kbconfig as K
from app import presets as P
from app import protocol as p
from app import update as U
from config_app import appsettings
from config_app import autoswitchpage as S

W, A_KEY, S_KEY, D, Q, E, R = 0x1A, 0x04, 0x16, 0x07, 0x14, 0x08, 0x15
TAB, C, F12 = 0x2B, 0x06, 0x45


class Board:
    """Keeps key fields, SOCD pairs, colours and lighting like the M75 HE does."""

    def __init__(self, modes=None):
        self.ids = sorted(p.HID_NAMES)[:60] + [0xE0, 0xE1, 0xE2]
        self.fields = {(k, x): 0 for k in self.ids for x in K.FIELDS.values()}
        self.fields.update({(k, p.LAYOUT_MODE): m for k, m in (modes or {}).items()})
        self.pairs, self.colors, self.light = {}, {}, None

    def __call__(self, report):
        cmd, n, body = report[2], report[1], report[4:]
        if cmd == p.CMD_KEY:
            out = b"\0"
            for i in range(1, n, 4):
                k, layout = body[i], body[i + 1]
                if body[0] == 1:
                    self.fields[k, layout] = body[i + 2] | body[i + 3] << 8
                v = self.fields.get((k, layout), 0)
                out += bytes([k, layout, v & 255, v >> 8])
            return out.ljust(60, b"\xff")
        if cmd == p.CMD_SOCD:
            if body[0] == 1:
                self.pairs[body[1]] = self.pairs[body[2]] = bytes(body[1:11])
            return (b"\0" + self.pairs.get(body[1], b"")).ljust(60, b"\0")
        raise AssertionError(f"unexpected command {cmd:#x}")

    def settings(self):
        keys = {}
        for slot, k in enumerate(self.ids):
            keys[slot] = {"id": k}
            for layout in K.FIELDS.values():
                K._store(keys[slot], layout, self.fields[k, layout])
        return {"global": {"actuation_mm": 2.0, "press_dead_mm": 0.0, "release_dead_mm": 0.0}, "keys": keys,
                "lighting": {"on": False, "mode": 1, "brightness": 2}}


class Setup(unittest.TestCase):
    def apply(self, board, game, **options):
        def colors(_request, c): board.colors = dict(c)
        def light(_request, x): board.light = x
        with (mock.patch.object(P, "read_settings", lambda _r: board.settings()),
              mock.patch.object(G, "read_settings", lambda _r: board.settings()),
              mock.patch.object(P, "write_global"), mock.patch.object(G, "write_key_colors", colors),
              mock.patch.object(G, "write_lighting", light), mock.patch.object(K.time, "sleep")):
            G.apply(board, game, **options)

    def advanced(self, board):
        return {k: board.fields[k, p.LAYOUT_MODE] & 15 for k in board.ids if board.fields[k, p.LAYOUT_MODE] & 15}

    def test_cs2_never_gets_socd_and_loses_every_old_pair(self):
        board = Board({A_KEY: 0x28, D: 0x28, R: 0x28, C: 0x28, W: 0x21})
        self.apply(board, "cs2", socd=True)
        self.assertEqual(self.advanced(board), {})
        self.assertEqual(board.pairs, {})

    def test_socd_is_opt_in(self):
        board = Board()
        self.apply(board, "pubg")
        self.assertEqual(self.advanced(board), {})
        self.apply(board, "pubg", socd=True)
        self.assertEqual(set(self.advanced(board)), {A_KEY, D, W, S_KEY, Q, E})

    def test_movement_gets_rapid_trigger(self):
        board = Board()
        self.apply(board, "valorant")
        self.assertEqual(board.fields[W, p.LAYOUT_MODE] >> 4, 2)
        self.assertEqual(board.fields[W, p.LAYOUT_DB0], 400)

    def test_only_game_keys_are_lit(self):
        board = Board()
        self.apply(board, "pubg", colors="keys", groups={W: "move", R: "weapon"})
        self.assertEqual({k for k, rgb in board.colors.items() if any(rgb)}, {W, R})
        self.assertEqual(set(board.colors), set(board.ids))      # the others are switched off
        self.assertEqual((board.light["on"], board.light["mode"]), (True, 21))

    def test_background_lights_every_key(self):
        board = Board()
        self.apply(board, "cs2", colors="all")
        self.assertTrue(all(any(rgb) for rgb in board.colors.values()))

    def test_lighting_can_be_kept(self):
        board = Board()
        self.apply(board, "cs2", colors="keep")
        self.assertEqual((board.colors, board.light), ({}, None))

    def test_normal_use_clears_gaming_features(self):
        board = Board({A_KEY: 0x28, D: 0x28, W: 0x20})
        self.apply(board, "normal", socd=True, colors="all")
        self.assertEqual({board.fields[k, p.LAYOUT_MODE] for k in (A_KEY, D, W)}, {0})
        self.assertIsNone(board.light)

    def test_rules_follow_the_setup(self):
        s = {"auto_rules": [{"exe": "CS2.exe", "config": 1}, {"exe": "x.exe", "config": 2}], "auto_default": 0,
             "auto_switch": False}
        G.add_rule(s, "cs2", 3)
        self.assertEqual(s["auto_rules"], [{"exe": "x.exe", "config": 2}, {"exe": "cs2.exe", "config": 3}])
        G.add_rule(s, "normal", 1)
        self.assertEqual((s["auto_default"], s["auto_switch"], len(s["auto_rules"])), (1, True, 2))


class Presets(unittest.TestCase):
    def test_cs2_preset_has_no_socd_and_valorant_keeps_it(self):
        self.assertEqual(P.PRESETS["cs2"]["socd"], [])
        self.assertTrue(P.PRESETS["fps"]["socd"])
        self.assertNotIn("CS2", P.PRESETS["fps"]["name"])


class PubgBinds(unittest.TestCase):
    FILE = ('ActionKeyList=((ActionName="Jump",Keys=((Key=SpaceBar))),(ActionName="ToggleCrouch",Keys=((Key=X))),'
            '(ActionName="Reload",Keys=((Key=R))),(ActionName="UseFirstAid",Keys=((Key=Eight))),'
            '(ActionName="ToggleInventory",Keys=((Key=I),(Key=Tab))),'
            '(ActionName="AutoSpectate",Keys=((Key=C,bCtrl=True))),(ActionName="ReplaySpeedUp",Keys=((Key=F12))),'
            '(ActionName="ADS",Keys=((Key=RightMouseButton),()))),AxisKeyList=('
            '(AxisName="MoveForward",Scale=1.000000,Keys=((Key=W))),(AxisName="MoveForward",Scale=-1.0,Keys=((Key=S))),'
            '(AxisName="MoveRight",Scale=-1.000000,Keys=((Key=A))),(AxisName="MoveRight",Scale=1.0,Keys=((Key=D))))')

    def test_groups_come_from_the_players_binds(self):
        got = G.pubg_binds(self.FILE)
        self.assertEqual(got, {0x2C: "action", 0x1B: "action", R: "weapon", 0x25: "heal", 0x0C: "info", TAB: "info",
                               W: "move", S_KEY: "move", A_KEY: "move", D: "move", 0x29: "info"})

    def test_a_file_without_movement_is_not_trusted(self):
        self.assertIsNone(G.pubg_binds("[/Script/Something]\nVolume=3"))

    def test_missing_file_falls_back_to_default_keys(self):
        with mock.patch.dict("os.environ", {"LOCALAPPDATA": "Z:/nowhere"}):
            groups, own = G.key_groups("pubg")
        self.assertFalse(own)
        self.assertEqual(groups[W], "move")

    def test_every_default_key_name_is_known(self):
        for game in G.GAMES:
            self.assertIsInstance(G.key_groups(game)[0], dict)


class Guard(unittest.TestCase):
    def test_checks_once_each_time_cs2_comes_to_the_front(self):
        g = A.Guard()
        seen = [g.tick("cs2.exe") for _ in range(8)]
        self.assertEqual(seen.count(True), 1)
        self.assertGreater(seen.index(True), A.STABLE_TICKS - 1)   # after Auto Switch had its turn
        g.tick("chrome.exe")
        self.assertTrue(any(g.tick("CS2.exe") for _ in range(8)))

    def test_other_games_are_not_checked(self):
        g = A.Guard()
        self.assertFalse(any(g.tick("VALORANT-Win64-Shipping.exe") for _ in range(8)))

    def test_offers_the_games_own_config_then_the_default(self):
        rules = [{"exe": "cs2.exe", "config": 3}]
        self.assertEqual(A.safe_config(rules, 1, "cs2.exe", 4), 3)
        self.assertEqual(A.safe_config(rules, 1, "cs2.exe", 3), 1)
        self.assertIsNone(A.safe_config([], 0, "cs2.exe", 4))
        self.assertIsNone(A.safe_config([], 4, "cs2.exe", 4))

    def test_finds_socd_keys_on_the_keyboard(self):
        board = Board({A_KEY: 0x28, D: 0x18, W: 0x21})
        with mock.patch.object(K, "read_key_ids", lambda _r: dict(enumerate(board.ids))):
            self.assertEqual(sorted(K.socd_keys(board)), [A_KEY, D])


class GuardInTheApp(unittest.TestCase):
    """The once-a-second check, with the keyboard and the program in front replaced."""

    def run_checks(self, **settings):
        s = {**appsettings.DEFAULTS, "auto_rules": [], **settings}
        found, switched = [], []

        class Now:                          # runs the worker at once instead of on a thread
            def __init__(self, target, **_kw): self.start = target
        with (mock.patch.object(S.A, "foreground_exe", lambda: "cs2.exe"), mock.patch("threading.Thread", Now),
              mock.patch.object(S, "find_socd", lambda: 4),
              mock.patch.object(S, "switch_keyboard", lambda c, _ok: switched.append(c) or True)):
            switcher = S.AutoSwitcher(s)
            switcher.timer.stop()
            switcher.socd_found.connect(lambda *a: found.append(a))
            for _ in range(8):
                switcher._check()
        return found, switched

    def test_warns_without_auto_switch(self):
        self.assertEqual(self.run_checks(auto_default=1), ([("Counter-Strike 2", 4, 1)], []))

    def test_looks_after_the_automatic_switch(self):
        found, switched = self.run_checks(auto_switch=True, auto_rules=[{"exe": "cs2.exe", "config": 4}])
        self.assertEqual((found, switched), ([("Counter-Strike 2", 4, 0)], [4]))

    def test_can_be_turned_off(self):
        self.assertEqual(self.run_checks(socd_guard=False), ([], []))


class BackupAll(unittest.TestCase):
    def test_each_config_is_read_while_it_is_active(self):
        class Link:
            now = 1
            request = None
        link = Link()
        def switch(_link, i): link.now = i
        with (mock.patch.object(B, "switch_config", switch),
              mock.patch.object(B, "read_settings", lambda _r: {"system": {"config": link.now}}),
              mock.patch.object(B, "read_settings_config", lambda _l: link.now),
              mock.patch.object(B, "capture", lambda _r, _m=None, s=None: {"read on": link.now}),
              mock.patch.object(B, "header", lambda _s, configs: configs)):
            got = B.capture_all(link)
        self.assertEqual(got, {str(i + 1): {"read on": i} for i in range(4)})
        self.assertEqual(list(got), ["1", "2", "3", "4"])
        self.assertEqual(link.now, 1)


class Names(unittest.TestCase):
    def test_named_and_unnamed_configs(self):
        s = {"config_names": ["", "PUBG"]}
        self.assertEqual([appsettings.config_name(s, i) for i in (1, 2, 4)], ["Config 1", "2 · PUBG", "Config 4"])
        appsettings.set_config_name(s, 4, "  My very long config name ")
        self.assertEqual(s["config_names"], ["", "PUBG", "", "My very long"])


class Update(unittest.TestCase):
    def test_only_a_higher_version_counts(self):
        self.assertTrue(U.newer("1.0.12", "1.0.9"))
        self.assertFalse(U.newer("1.0.9", "1.0.9"))
        self.assertFalse(U.newer("1.0.8", "1.0.9"))
        for bad in ("", "dev", "1.0.x", "9.9.9/../evil"):
            self.assertFalse(U.newer(bad, "1.0.9"))
        self.assertFalse(U.newer("1.0.12", "dev"))

    def test_checked_once_a_day_and_never_when_off(self):
        s = {"update_check": True, "update_checked": 1000.0}
        self.assertFalse(U.due(s, 1000.0 + 3600, "1.0.9"))
        self.assertTrue(U.due(s, 1000.0 + U.DAY, "1.0.9"))
        self.assertTrue(U.due(s, 0.0, "1.0.9"))                # clock was set back
        self.assertFalse(U.due({**s, "update_check": False}, 1000.0 + U.DAY, "1.0.9"))
        self.assertFalse(U.due(s, 1000.0 + U.DAY, "dev"))

    def test_latest_reads_the_tag(self):
        reply = mock.MagicMock()
        reply.__enter__.return_value.read.return_value = b'{"tag_name": "v1.0.12"}'
        with mock.patch.object(U.urllib.request, "urlopen", return_value=reply) as call:
            self.assertEqual(U.latest(), "1.0.12")
        self.assertEqual(call.call_args[0][0].get_header("User-agent"), "OpenHEConfig")


if __name__ == "__main__":
    unittest.main()
