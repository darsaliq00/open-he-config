"""One-click typing layouts (Dvorak, Colemak, Workman) stored in the keyboard.

Each layout puts new key codes on the base layer (FN0) of the letter and punctuation keys, so it works
on any PC with Windows left on the US QWERTY layout. QWERTY puts every one of those keys back to itself.
Fn layers 1-3 are not touched.
"""

from .kbconfig import read_settings, write_each

# HID codes of the characters that move
CODES = {**{chr(ord("a") + i): 0x04 + i for i in range(26)},
         "-": 0x2D, "=": 0x2E, "[": 0x2F, "]": 0x30, ";": 0x33, "'": 0x34, ",": 0x36, ".": 0x37, "/": 0x38}

# physical keys, as printed on a US QWERTY board, row by row
QWERTY = ("-=", "qwertyuiop[]", "asdfghjkl;'", "zxcvbnm,./")

LAYOUTS = {
    "qwerty": {"name": "QWERTY", "about": "Every letter and punctuation key back to what is printed on it.",
               "rows": QWERTY},
    "dvorak": {"name": "Dvorak", "about": "Vowels on the left home row, common consonants on the right.",
               "rows": ("[]", "',.pyfgcrl/=", "aoeuidhtns-", ";qjkxbmwvz")},
    "colemak": {"name": "Colemak", "about": "Keeps Z X C V and most shortcuts in place; moves 17 keys.",
                "rows": ("-=", "qwfpgjluy;[]", "arstdhneio'", "zxcvbkm,./")},
    "colemak_dh": {"name": "Colemak-DH", "about": "Colemak with D and H moved down, off the centre column.",
                   "rows": ("-=", "qwfpbjluy;[]", "arstgmneio'", "zxcdvkh,./")},
    "workman": {"name": "Workman", "about": "Puts the most used letters where fingers rest and reach least.",
                "rows": ("-=", "qdrwbjfup;[]", "ashtgyneoi'", "zxmcvkl,./")},
}


def mapping(layout_id: str) -> dict[int, int]:
    """{key id of the physical key: code it sends} for every key the layouts move."""
    out = {}
    for phys_row, row in zip(QWERTY, LAYOUTS[layout_id]["rows"]):
        assert len(phys_row) == len(row), (layout_id, row)
        for phys, char in zip(phys_row, row):
            out[CODES[phys]] = CODES[char]
    return out


def current(settings: dict) -> str | None:
    """The layout the base layer matches, or None if it matches none of them."""
    by_id = {k["id"]: k for k in settings["keys"].values()}
    for lid in LAYOUTS:
        m = mapping(lid)
        if all(by_id[k].get("fn0") == code for k, code in m.items() if k in by_id):
            return lid
    return None


def apply(request, layout_id: str, progress=lambda text: None) -> int:
    """Write the layout to the base layer of the active config. Returns how many keys changed."""
    s = read_settings(request)
    by_id = {k["id"]: k for k in s["keys"].values()}
    items = [(by_id[k], {"fn0": code}) for k, code in mapping(layout_id).items()
             if k in by_id and by_id[k].get("fn0") != code]
    if items:
        progress(f"Writing {len(items)} key(s)…")
        write_each(request, items)
    return len(items)
