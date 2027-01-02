"""Whole-config setups for one game: trigger settings, SOCD and colours, plus the Auto Switch rule.

The trigger part goes through app/presets.py. Colours follow what a key does in the game. For PUBG
that is read from the game's own settings file, so changed binds are followed; other games use their
default binds. The file is only ever read.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from . import presets as P
from . import protocol as p
from .kbconfig import read_settings, write_key_colors, write_lighting

CUSTOM_EFFECT = 21          # the "Custom per-key colours" lighting effect

FAST = {"touch": "rt", "actuation": 0.4, "rt_press": 0.1, "rt_release": 0.1}
QUICK = {"touch": "rt", "actuation": 0.6, "rt_press": 0.15, "rt_release": 0.15}
STEADY = {"touch": "single", "actuation": 1.2}
AD, WS, QE = (P.A, P.D), (P.W, P.S), (P.Q, P.E)

GAMES = {
    "pubg": {
        "name": "PUBG", "exe": "TslGame.exe", "global_mm": 2.0,
        "groups": [(P.MOVE, FAST), (P.ACTION, QUICK)], "socd": [AD, WS, QE], "socd_ok": True,
        "socd_note": "KRAFTON has not said clearly whether SOCD is allowed in PUBG, and its rules threaten a ban for "
                     "hardware that gives an unfair advantage. Turning it on is at your own risk.",
        "keys": {"move": "W A S D", "weapon": "1 2 3 4 5 R B G", "heal": "7 8 9 0 - `",
                 "action": "Q E F Z X C V H Space LShift LCtrl LAlt =", "info": "Esc Tab I M N T"},
        "colors": {"move": (255, 110, 0), "weapon": (255, 0, 0), "heal": (0, 255, 40), "action": (255, 200, 0),
                   "info": (0, 90, 255)}, "background": (16, 8, 0),
    },
    "cs2": {
        "name": "CS2", "exe": "cs2.exe", "global_mm": 2.0,
        "groups": [(P.MOVE, FAST), (P.ACTION, STEADY)], "socd": [], "socd_ok": False,
        "socd_note": "Valve kicks players for SOCD in Counter-Strike 2, so this setup removes it. Rapid trigger "
                     "stays on.",
        "keys": {"move": "W A S D", "weapon": "1 2 3 4 5 R Q G", "heal": "6 7 8 9 0",
                 "action": "E F B Space LShift LCtrl", "info": "Esc Tab T Y U M Z X C V `"},
        "colors": {"move": (255, 130, 0), "weapon": (255, 30, 0), "heal": (0, 255, 60), "action": (255, 220, 120),
                   "info": (0, 110, 255)}, "background": (0, 4, 24),
    },
    "valorant": {
        "name": "Valorant", "exe": "VALORANT-Win64-Shipping.exe", "global_mm": 2.0,
        "groups": [(P.MOVE, FAST), (P.ACTION, QUICK)], "socd": [AD, WS], "socd_ok": True,
        "socd_note": "Riot's tournament rules have allowed SOCD, but there is no clear answer for ranked games. "
                     "Turning it on is at your own risk.",
        "keys": {"move": "W A S D", "weapon": "1 2 3 4 R G", "heal": "Q E C X",       # heal = abilities here
                 "action": "F B Space LShift LCtrl", "info": "Esc Tab M V T Y Z U N Enter"},
        "colors": {"move": (255, 40, 60), "weapon": (255, 255, 255), "heal": (0, 255, 190),
                   "action": (255, 120, 0), "info": (120, 0, 255)}, "background": (0, 20, 18),
    },
    "normal": {
        "name": "Normal use", "exe": None, "global_mm": 1.8,
        "groups": [(P.MOVE + P.ACTION, {"touch": "global"})], "socd": [], "socd_ok": False,
        "socd_note": "Plain typing: rapid trigger, SOCD and DKS are turned off. The lighting is left as it is.",
        "keys": {}, "colors": {}, "background": None,
    },
}

_IDS = {name.upper(): code for code, name in p.HID_NAMES.items()}

# ---------------------------------------------------------------- PUBG's own binds

PUBG_FILE = Path("TslGame") / "Saved" / "Config" / "WindowsNoEditor" / "GameUserSettings.ini"

_PUBG_ACTIONS = {
    "move": "MoveForward MoveRight",
    "weapon": "Weapon_1 Weapon_2 Weapon_3 Weapon_4 Weapon_5 Reload ToggleFiringMode ToggleThrowableItemWheel Fire ADS "
              "Targeting UseGrenade UseSmokeBomb UseStickyBomb UseDecoyGrenade UseBluezoneGrenade",
    "heal": "UseHealItem UseBoostItem UseFirstAid UseMedKit UseBandage UsePainKiller ToggleHealItemWheel",
    "action": "Jump JumpOnly VaultOnly ToggleCrouch Crouch ToggleProne Prone Sprint Walk HoldBreath Interact "
              "SecondaryInteraction PeekLeft PeekRight HoldRotation ToggleCamera ToggleAutoRun Unarm WeaponInspection",
    "info": "ToggleMap ToggleInventory ToggleExtendedMinimap ToggleMinimapCenter PushToTalk IncreaseZeroing "
            "DecreaseZeroing SetMapMarkerAtCurrentPosition DeleteMyMarker ToggleRadioMessageTextWheel ToggleEmoteWheel "
            "ToggleVehicleRadio VehicleRadioNextChannel SoundDucking ToggleDirectMessageInGame",
}
_PUBG_GROUP = {action: group for group, actions in _PUBG_ACTIONS.items() for action in actions.split()}
_PRIORITY = list(_PUBG_ACTIONS)         # a key with several actions takes the first of these groups

# Unreal's key names, where they differ from the names in protocol.HID_NAMES
_UNREAL = {
    "One": "1", "Two": "2", "Three": "3", "Four": "4", "Five": "5", "Six": "6", "Seven": "7", "Eight": "8",
    "Nine": "9", "Zero": "0", "Hyphen": "-", "Equals": "=", "Tilde": "`", "SpaceBar": "Space", "Escape": "Esc",
    "CapsLock": "Caps", "BackSpace": "Bksp", "LeftShift": "LShift", "LeftControl": "LCtrl", "LeftAlt": "LAlt",
    "RightShift": "RShift", "RightControl": "RCtrl", "RightAlt": "RAlt", "Insert": "Ins", "Delete": "Del",
    "PageUp": "PgUp", "PageDown": "PgDn", "Comma": ",", "Period": ".", "Slash": "/", "Semicolon": ";", "Quote": "'",
    "LeftBracket": "[", "RightBracket": "]", "Backslash": "\\",
}
_BIND = re.compile(r'\((?:ActionName|AxisName)="(\w+)"(.*?)(?=\((?:ActionName|AxisName)="|$)', re.S)


def pubg_binds(text: str) -> dict[int, str] | None:
    """key id -> group from the text of GameUserSettings.ini, or None when it holds no usable binds."""
    out = {_IDS["ESC"]: "info"}
    for action, rest in _BIND.findall(text):
        group = _PUBG_GROUP.get(action)
        if group is None:
            continue
        for name in re.findall(r"\(Key=(\w+)\)", rest):       # binds with Ctrl/Alt/Shift are skipped
            key = _IDS.get(_UNREAL.get(name, name).upper())
            if key is not None and (key not in out or _PRIORITY.index(group) < _PRIORITY.index(out[key])):
                out[key] = group
    return out if list(out.values()).count("move") >= 4 else None


def key_groups(game_id: str) -> tuple[dict[int, str], bool]:
    """(key id -> group, True when they are the player's own binds)."""
    if game_id == "pubg" and os.environ.get("LOCALAPPDATA"):
        try:
            text = (Path(os.environ["LOCALAPPDATA"]) / PUBG_FILE).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            text = ""
        binds = pubg_binds(text)
        if binds:
            return binds, True
    return {_IDS[name.upper()]: group for group, names in GAMES[game_id]["keys"].items()
            for name in names.split()}, False


# ---------------------------------------------------------------- writing

def apply(request, game_id: str, socd: bool = False, colors: str = "keys", groups: dict[int, str] | None = None,
          progress=lambda text: None) -> None:
    """Set up the active config for a game. SOCD is only added when asked for and the game tolerates it.

    `colors`: "keys" lights only the game's keys, "all" adds a dim background, "keep" leaves the lighting."""
    game = GAMES[game_id]
    P.run(request, {**game, "socd": game["socd"] if socd and game["socd_ok"] else [], "sprint": False},
          progress, clear_all=True)
    if colors == "keep" or not game["colors"]:
        return
    s = read_settings(request)
    groups = key_groups(game_id)[0] if groups is None else groups
    base = game["background"] if colors == "all" else (0, 0, 0)
    progress("Key colours…")
    write_key_colors(request, {k["id"]: game["colors"][groups[k["id"]]] if k["id"] in groups else base
                               for k in s["keys"].values()})
    progress("Lighting…")
    write_lighting(request, {**s["lighting"], "on": True, "mode": CUSTOM_EFFECT, "brightness": p.MAX_LIGHT_LEVEL})


def add_rule(settings: dict, game_id: str, config: int) -> None:
    """Make Auto Switch use `config` for the game ("normal": for everything without a rule)."""
    exe = GAMES[game_id]["exe"]
    if exe is None:
        settings["auto_default"] = config
    else:
        settings["auto_rules"] = [r for r in settings["auto_rules"] if r["exe"].lower() != exe.lower()] + \
                                 [{"exe": exe, "config": config}]
    settings["auto_switch"] = True
