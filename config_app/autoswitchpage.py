"""Auto Switch page: pick which onboard config each game uses; the app switches while it runs
(also from the tray)."""

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QPushButton,
                               QTableWidget, QVBoxLayout, QWidget)

from app import autoswitch as A
from app import backup as B
from app import protocol as p
from app.kbconfig import ReadError, socd_keys
from kbui.widgets import card, label, row

from . import appsettings
from .link import Link, writes_ok

OWN_EXES = {"openheconfig.exe", "python.exe", "pythonw.exe"}   # this app itself: never a reason to switch


def switch_keyboard(config: int, approved: list[str]) -> bool:
    """Put the plugged-in keyboard on config 1-4. False if it already was; raises ReadError if it cannot.

    `approved` is the "write_allowed" setting: other untested boards are only read."""
    link = Link()
    try:
        if not link.open():
            raise ReadError("keyboard not found")
        if B.read_settings_config(link) == config - 1:
            return False
        reply = link.request(p.req_order(p.ORDER_PROTOCOL_VERSION))
        if reply is None:
            raise ReadError("keyboard did not answer")
        link.allow_writes = writes_ok(link.pid, p.parse_order(p.ORDER_PROTOCOL_VERSION, reply), approved)
        B.switch_config(link, config - 1)
        return True
    finally:
        link.close()


def find_socd() -> int:
    """The active config (1-4) if it has SOCD keys, else 0. Only reads; raises ReadError if it cannot."""
    link = Link()
    try:
        if not link.open():
            raise ReadError("keyboard not found")
        config = B.read_settings_config(link)
        if config is None:
            raise ReadError("keyboard did not answer")
        return config + 1 if socd_keys(link.request) else 0
    finally:
        link.close()


class AutoSwitcher(QObject):
    """Watches the program in front once a second and switches the keyboard's config by the rules."""

    switched = Signal(int)          # config 1-4 the keyboard was just switched to
    status = Signal(str)
    socd_found = Signal(str, int, int)   # game in front, active config with SOCD, config to offer (0 = none)

    def __init__(self, settings: dict):
        super().__init__()
        self.settings = settings
        self.chooser = A.Chooser([], 0)
        self.guard = A.Guard()
        self.timer = QTimer(self, interval=1000, timeout=self._check)
        self.busy = False
        self.last_exe = None
        self.reload()

    def reload(self):
        s = self.settings
        self.chooser = A.Chooser(s["auto_rules"], s["auto_default"])
        self.switching = bool(s["auto_switch"] and (s["auto_rules"] or s["auto_default"]))
        if self.switching or s["socd_guard"]:
            self.timer.start()
        else:
            self.timer.stop()

    def _check(self):
        if self.busy:
            return
        exe = A.foreground_exe()
        own = (exe or "").lower() in OWN_EXES
        look = self.guard.tick(exe, own) and self.settings["socd_guard"]
        want = self._rules(exe, own) if self.switching else None
        if want:
            self.switch(want)
            if look:
                self.guard.again()
        elif look:
            self._look_for_socd(exe)

    def _rules(self, exe, own):
        if exe != self.last_exe and not own:
            self.last_exe = exe
            want = self.chooser.target(exe)
            self.status.emit(f"In front: {exe or 'nothing'}" + (f", wants config {want}" if want else ""))
        return self.chooser.tick(exe, own)

    def _look_for_socd(self, exe: str):
        import threading
        self.busy = True

        def work():
            try:
                config = find_socd()
                if config:
                    s = self.settings
                    self.socd_found.emit(A.NO_SOCD[exe.lower()], config,
                                         A.safe_config(s["auto_rules"], s["auto_default"], exe, config) or 0)
            except Exception as e:      # keyboard unplugged or busy: looked at again next time the game comes up
                self.status.emit(f"Could not check for SOCD: {e}")
            finally:
                self.busy = False

        threading.Thread(target=work, name="socd-guard", daemon=True).start()

    def switch(self, config: int):
        """Put the keyboard on config 1-4 in the background; `switched` or `status` tells how it went."""
        import threading
        if self.busy:
            return
        self.busy = True

        def work():
            try:
                if switch_keyboard(config, self.settings["write_allowed"]):
                    self.switched.emit(config)
                    self.guard.again()
            except Exception as e:      # keyboard unplugged, busy or read-only: try again later
                self.status.emit(f"Could not switch to config {config}: {e}")
                self.chooser.failed()
            finally:
                self.busy = False

        threading.Thread(target=work, name="auto-switch", daemon=True).start()


class AutoSwitchPage(QWidget):
    def __init__(self, switcher: AutoSwitcher, settings: dict):
        super().__init__()
        self.switcher, self.settings = switcher, settings
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 0)
        v.setSpacing(16)
        v.addWidget(label("Auto Switch", "bigheading"))

        c, cv = card()
        c.setMaximumWidth(720)
        t = label("Give each game its own onboard config. While the app runs (also from the tray), the keyboard "
                  "switches when the game comes to the front, and back when it does not.", "muted")
        t.setWordWrap(True)
        cv.addWidget(t)
        self.enable = QCheckBox("Switch configs automatically")
        self.enable.setChecked(settings["auto_switch"])
        self.enable.toggled.connect(self._enabled)
        cv.addWidget(self.enable)
        self.default = QComboBox()
        self.default.addItem("Leave it as it is", 0)
        self.default.activated.connect(self._changed)
        cv.addLayout(row("When no game below is in front", self.default))
        self.socd_guard = QCheckBox("Warn me when Counter-Strike 2 is in front and the keyboard has SOCD on")
        self.socd_guard.setChecked(settings["socd_guard"])
        self.socd_guard.toggled.connect(self._guard)
        cv.addWidget(self.socd_guard)
        t = label("Valve kicks players for SOCD (snap tap). The warning shows in the Windows notification area, and "
                  "clicking it switches to another config. A game in exclusive full screen can hide it.", "note")
        t.setWordWrap(True)
        cv.addWidget(t)
        v.addWidget(c)

        c, cv = card()
        c.setMaximumWidth(720)
        cv.addWidget(label("Games", "heading"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Program", "Config", ""])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 170)
        self.table.setColumnWidth(2, 90)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setMinimumHeight(220)
        cv.addWidget(self.table)
        h = QHBoxLayout()
        self.pick = QComboBox()
        self.pick.setEditable(True)
        self.pick.setMinimumWidth(280)
        self.pick.lineEdit().setPlaceholderText("Game's program, e.g. TslGame.exe")
        h.addWidget(self.pick, 1)
        refresh = QPushButton("Running programs")
        refresh.clicked.connect(self._fill_running)
        h.addWidget(refresh)
        self.pick_cfg = QComboBox()
        h.addWidget(self.pick_cfg)
        add = QPushButton("Add")
        add.setObjectName("save")
        add.setProperty("dirty", True)
        add.clicked.connect(self._add)
        h.addWidget(add)
        cv.addLayout(h)
        tip = label("Start the game first, then pick it from Running programs. The name is the game's .exe "
                    "file, for example TslGame.exe for PUBG.", "note")
        tip.setWordWrap(True)
        cv.addWidget(tip)
        v.addWidget(c)

        self.status = label("", "note")
        v.addWidget(self.status)
        v.addStretch()
        switcher.status.connect(self.status.setText)
        switcher.switched.connect(lambda c: self.status.setText(f"Switched the keyboard to config {c}."),
                                  Qt.QueuedConnection)
        self._fill_running()
        self._load()

    def showEvent(self, e):
        super().showEvent(e)
        self._load()

    def _load(self):
        """Show the saved settings; names and rules can change on other pages."""
        s = self.settings
        self.enable.blockSignals(True)
        self.enable.setChecked(s["auto_switch"])
        self.enable.blockSignals(False)
        picked = self.pick_cfg.currentData() or 1
        self.default.clear()
        self.default.addItem("Leave it as it is", 0)
        self.pick_cfg.clear()
        for i in range(1, 5):
            self.default.addItem(appsettings.config_name(s, i), i)
            self.pick_cfg.addItem(appsettings.config_name(s, i), i)
        self.default.setCurrentIndex(max(0, self.default.findData(s["auto_default"])))
        self.pick_cfg.setCurrentIndex(picked - 1)
        self._render()

    # ---------- table ----------

    def _render(self):
        rules = self.settings["auto_rules"]
        self.table.setRowCount(0)
        self.table.setRowCount(len(rules))
        for r, rule in enumerate(rules):
            self.table.setCellWidget(r, 0, label(rule["exe"], "value"))
            box = QComboBox()
            for i in range(1, 5):
                box.addItem(appsettings.config_name(self.settings, i), i)
            box.setCurrentIndex(rule["config"] - 1)
            box.activated.connect(lambda _=0, r=r, box=box: self._set_config(r, box.currentData()))
            self.table.setCellWidget(r, 1, box)
            rm = QPushButton("Remove")
            rm.setObjectName("link")
            rm.clicked.connect(lambda _=False, r=r: self._remove(r))
            self.table.setCellWidget(r, 2, rm)

    def _fill_running(self):
        current = self.pick.currentText()
        self.pick.clear()
        names = [n for n in A.windowed_programs() if n.lower() not in OWN_EXES | {"explorer.exe"}]
        self.pick.addItems(names)
        self.pick.setEditText(current)

    def _add(self):
        exe = self.pick.currentText().strip()
        if not exe:
            return
        if not exe.lower().endswith(".exe"):
            exe += ".exe"
        rules = [r for r in self.settings["auto_rules"] if r["exe"].lower() != exe.lower()]
        rules.append({"exe": exe, "config": self.pick_cfg.currentData()})
        self.settings["auto_rules"] = rules
        self.pick.setEditText("")
        self._changed()
        self._render()

    def _remove(self, r):
        del self.settings["auto_rules"][r]
        self._changed()
        self._render()

    def _set_config(self, r, config):
        self.settings["auto_rules"][r]["config"] = config
        self._changed()

    # ---------- saving ----------

    def _guard(self, on):
        self.settings["socd_guard"] = on
        appsettings.save(self.settings)
        self.switcher.reload()
        self.status.setText("Saved.")

    def _enabled(self, on):
        self.settings["auto_switch"] = on
        self._changed()

    def _changed(self, *_):
        self.settings["auto_default"] = self.default.currentData()
        appsettings.save(self.settings)
        self.switcher.reload()
        on = self.settings["auto_switch"]
        self.status.setText("Saved." + ("" if on else " Turn on \"Switch configs automatically\" to use it."))
