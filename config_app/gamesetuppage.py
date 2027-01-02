"""Game Setup page: sets up one onboard config for a game in one go (trigger, SOCD, colours, name and
Auto Switch rule). The config's old contents are saved to a backup file first."""

import time
from datetime import datetime

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from app import backup as B
from app import games as G
from app.kbconfig import read_settings
from app.paths import data_dir
from kbui.widgets import card, label, row

from . import appsettings
from .backuppage import _macro_copies

SAVE_PAUSE = 3.0      # a setting written right before a config switch can be lost: let the keyboard store it
COLORS = (("Light only the game's keys", "keys"), ("Game keys on a dim background", "all"),
          ("Keep the lighting as it is", "keep"))


class GameSetupPage(QWidget):
    def __init__(self, win, switcher, settings: dict):
        super().__init__()
        self.win, self.switcher, self.settings = win, switcher, settings
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 0)
        v.setSpacing(16)
        v.addWidget(label("Game Setup", "bigheading"))

        c, cv = card()
        c.setMaximumWidth(720)
        t = label("Pick a game and one of the keyboard's four configs. The app saves a backup of that config, then "
                  "sets trigger, colours and automatic switching for the game.", "muted")
        t.setWordWrap(True)
        cv.addWidget(t)
        self.game = QComboBox()
        for gid, game in G.GAMES.items():
            self.game.addItem(game["name"], gid)
        self.game.activated.connect(self._game_changed)
        cv.addLayout(row("Game", self.game))
        self.slot = QComboBox()
        cv.addLayout(row("Put it in", self.slot))
        self.colors = QComboBox()
        for text, value in COLORS:
            self.colors.addItem(text, value)
        cv.addLayout(row("Colours", self.colors))
        self.color_note = label("", "note")
        self.color_note.setWordWrap(True)
        cv.addWidget(self.color_note)
        self.socd = QCheckBox("Add SOCD (snap tap) to the movement keys")
        cv.addWidget(self.socd)
        self.socd_note = label("", "note")
        self.socd_note.setWordWrap(True)
        cv.addWidget(self.socd_note)
        self.auto = QCheckBox()
        self.auto.setChecked(True)
        cv.addWidget(self.auto)
        h = QHBoxLayout()
        self.btn = QPushButton("Set up")
        self.btn.setObjectName("save")
        self.btn.setProperty("dirty", True)
        self.btn.clicked.connect(self.set_up)
        h.addWidget(self.btn)
        h.addStretch()
        cv.addLayout(h)
        self.status = label("", "note")
        self.status.setWordWrap(True)
        cv.addWidget(self.status)
        v.addWidget(c)
        v.addStretch()
        self._fill_slots()
        self._game_changed()

    def showEvent(self, e):
        super().showEvent(e)
        self._fill_slots()
        self._game_changed()

    def _fill_slots(self):
        slot = self.slot.currentData() or 1
        self.slot.clear()
        for i in range(1, 5):
            self.slot.addItem(appsettings.config_name(self.settings, i), i)
        self.slot.setCurrentIndex(slot - 1)

    def _game_changed(self, *_):
        gid = self.game.currentData()
        game = G.GAMES[gid]
        rules = {r["exe"].lower(): r["config"] for r in self.settings["auto_rules"]}
        known = rules.get(game["exe"].lower()) if game["exe"] else self.settings["auto_default"]
        if known:
            self.slot.setCurrentIndex(known - 1)
        self.socd.setChecked(False)
        self.socd.setEnabled(game["socd_ok"])
        self.socd_note.setText(game["socd_note"])
        self.colors.setEnabled(bool(game["colors"]))
        if not game["colors"]:
            self.color_note.setText("")
        elif G.key_groups(gid)[1]:
            self.color_note.setText("Uses your own key binds, read from the game's settings file.")
        else:
            self.color_note.setText("Uses the game's default key binds.")
        self.auto.setText(f"Switch to it automatically when {game['name']} is in front" if game["exe"] else
                          "Switch to it when no game is in front")

    def _progress(self, text):
        self.win.bridge.done.emit(lambda _: self.status.setText(text), None)

    def set_up(self):
        win = self.win
        if not win.settings or win.busy or self.switcher.busy:
            self.status.setText("Connect the keyboard and wait for it to be read first.")
            return
        if not win.link.allow_writes:
            self.status.setText("Writes are off for this keyboard. Press Read from keyboard to allow them.")
            return
        gid, slot = self.game.currentData(), self.slot.currentData()
        game, socd, colors = G.GAMES[gid], self.socd.isChecked(), self.colors.currentData()
        if not win.ask(f"Set up {appsettings.config_name(self.settings, slot)} for {game['name']}?\n\n"
                       "This replaces its trigger settings on the gaming keys and removes SOCD and DKS from "
                       "every key" + (", then adds SOCD to the movement keys" if socd else "") + ". A backup of the "
                       "config is saved first."
                       + ("\n\nChanges you have not written yet are discarded." if win._has_pending() else "")):
            return
        folder = data_dir() / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"before-{gid}-config{slot}-{datetime.now():%Y-%m-%d_%H%M%S}.ohe.json"
        link = win.link
        self.switcher.busy = True           # no automatic switch in the middle of writing

        def work(req):
            if B.read_settings_config(link) != slot - 1:
                self._progress(f"Switching to config {slot}…")
                B.switch_config(link, slot - 1)
            s = read_settings(req)
            if s["system"]["config"] != slot - 1:
                raise ValueError(f"the keyboard is not on config {slot}")
            self._progress("Saving a backup…")
            B.save(path, B.header(s, {str(slot): B.capture(req, _macro_copies(), s)}))
            G.apply(req, gid, socd, colors, progress=self._progress)
            self._progress("Storing it in the keyboard…")
            time.sleep(SAVE_PAUSE)

        def done(r):
            self.switcher.busy = False
            if isinstance(r, Exception):
                saved = f" The old config is saved in {path}." if path.exists() else ""
                self.status.setText(f"Setup failed: {r}.{saved}")
            else:
                appsettings.set_config_name(self.settings, slot, game["name"])
                if self.auto.isChecked():
                    G.add_rule(self.settings, gid, slot)
                appsettings.save(self.settings)
                self.switcher.reload()
                self._fill_slots()
                self.status.setText(f"{game['name']} is set up in config {slot}. Backup of the old config: {path}"
                                    + (". Keep this app running (the tray is enough) so the keyboard switches by "
                                       "itself." if self.auto.isChecked() else ""))
            win.read(force=True)

        win.run(work, done)
