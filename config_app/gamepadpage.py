"""Gamepad page: turn key travel into a virtual Xbox controller (see app/gamepad.py)."""

import copy

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QInputDialog,
                               QPushButton, QSpinBox, QTableWidget, QVBoxLayout, QWidget)

from app import gamepad as G
from app import vigem
from app.layout import RK_KEYS as KEYS
from kbui import theme
from kbui.widgets import card, label, row

from . import appsettings


class PadView(QWidget):
    """Both sticks, both triggers and the buttons held, as the game sees them."""

    def __init__(self):
        super().__init__()
        self.axes = dict.fromkeys(("LX", "LY", "RX", "RY", "LT", "RT"), 0.0)
        self.pressed: set[str] = set()
        self.setMinimumSize(620, 190)

    def show_state(self, axes, pressed):
        if axes != self.axes or pressed != self.pressed:
            self.axes, self.pressed = dict(axes), set(pressed)
            self.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        f = QFont()
        f.setFamilies(["Segoe UI"])
        f.setPointSizeF(8.5)
        qp.setFont(f)
        a = self.axes

        def stick(cx, title, x, y):
            r = 58
            qp.setPen(QPen(QColor(theme.LINE), 1.5))
            qp.setBrush(QColor("#fafbfc"))
            qp.drawEllipse(QPointF(cx, 80), r, r)
            qp.drawLine(QPointF(cx - r, 80), QPointF(cx + r, 80))
            qp.drawLine(QPointF(cx, 80 - r), QPointF(cx, 80 + r))
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(theme.ACCENT))
            qp.drawEllipse(QPointF(cx + x * (r - 9), 80 - y * (r - 9)), 9, 9)
            qp.setPen(QColor(theme.MUTED))
            qp.drawText(QRectF(cx - 70, 144, 140, 18), Qt.AlignCenter, f"{title}  {x:+.2f}, {y:+.2f}")

        def trigger(x, title, v):
            h = 116
            qp.setPen(QPen(QColor(theme.LINE), 1.5))
            qp.setBrush(QColor("#fafbfc"))
            qp.drawRoundedRect(QRectF(x, 22, 22, h), 5, 5)
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(theme.ACCENT))
            qp.drawRoundedRect(QRectF(x, 22 + h * (1 - v), 22, h * v), 5, 5)
            qp.setPen(QColor(theme.MUTED))
            qp.drawText(QRectF(x - 20, 144, 62, 18), Qt.AlignCenter, f"{title} {v * 100:.0f}%")

        trigger(10, "LT", a["LT"])
        stick(140, "Left", a["LX"], a["LY"])
        stick(300, "Right", a["RX"], a["RY"])
        trigger(400, "RT", a["RT"])
        x, y = 450, 22
        for i, b in enumerate(G.BUTTONS):
            on = b in self.pressed
            rect = QRectF(x + (i % 3) * 56, y + (i // 3) * 26, 50, 21)
            qp.setPen(QPen(QColor(theme.ACCENT if on else theme.LINE), 1.2))
            qp.setBrush(QColor(theme.ACCENT) if on else QColor("#fafbfc"))
            qp.drawRoundedRect(rect, 5, 5)
            qp.setPen(QColor("#ffffff" if on else theme.MUTED))
            qp.drawText(rect, Qt.AlignCenter, b)


class Notifier(QObject):
    """Engine changes can come from the key hook's thread (Ctrl+Alt+J); this moves them to the UI thread."""
    changed = Signal()


class GamepadPage(QWidget):
    COLS = ("Key", "Controller input", "Dead zone in %", "Dead zone out %", "Button at %")

    def __init__(self, engine: G.Engine, profiles: G.Profiles, settings: dict, win=None):
        super().__init__()
        self.engine, self.profiles, self.settings, self.win = engine, profiles, settings, win
        self.profile = profiles.get(settings["gamepad_profile"])
        self._loading = False
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 0)
        v.setSpacing(16)
        v.addWidget(label("Gamepad", "bigheading"))

        c, cv = card()
        c.setMaximumWidth(860)
        cv.addWidget(label("Analog keys as a controller", "heading"))
        t = label("Bound keys act as an Xbox controller: press W halfway and the stick moves halfway. Games, "
                  "Steam and Xbox Remote Play see a normal wired controller. Ctrl+Alt+J turns it off from inside a "
                  "game.", "muted")
        t.setWordWrap(True)
        cv.addWidget(t)
        h = QHBoxLayout()
        self.btn_on = QPushButton("Turn on controller")
        self.btn_on.setObjectName("save")
        self.btn_on.setProperty("dirty", True)
        self.btn_on.clicked.connect(self.toggle)
        self.btn_driver = QPushButton("Install controller driver…")
        self.btn_driver.clicked.connect(self.install_driver)
        h.addWidget(self.btn_on)
        h.addWidget(self.btn_driver)
        h.addStretch()
        cv.addLayout(h)
        self.state = label("", "note")
        self.state.setWordWrap(True)
        cv.addWidget(self.state)
        self.view = PadView()
        cv.addWidget(self.view)
        v.addWidget(c)

        c, cv = card()
        c.setMaximumWidth(860)
        cv.addWidget(label("Profile", "heading"))
        h = QHBoxLayout()
        self.pick = QComboBox()
        self.pick.setMinimumWidth(220)
        self.pick.currentTextChanged.connect(self.load_profile)
        h.addWidget(self.pick)
        for text, fn in (("Save", self.save), ("Save as…", self.save_as), ("Delete", self.delete)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            h.addWidget(b)
            if text == "Delete":
                self.btn_delete = b
        h.addStretch()
        cv.addLayout(h)
        self.conflict = QComboBox()
        for k, text in G.CONFLICTS.items():
            self.conflict.addItem(text, k)
        self.conflict.currentIndexChanged.connect(self._edited)
        cv.addLayout(row("Opposite keys on one stick (A and D)", self.conflict))
        self.block = QCheckBox("Hide bound keys from games while the controller is on")
        self.block.setToolTip("Otherwise a game sees both W and the stick.")
        self.block.toggled.connect(self._edited)
        cv.addWidget(self.block)

        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setMinimumHeight(360)
        self.table.setStyleSheet("QComboBox, QSpinBox { margin: 4px 6px; padding: 3px 4px; }"
                                 "QSpinBox::up-button, QSpinBox::down-button { width: 0px; border: 0; image: none; }")
        cv.addWidget(self.table)
        h = QHBoxLayout()
        add = QPushButton("Add key")
        add.clicked.connect(self._add_key)
        rem = QPushButton("Remove selected")
        rem.clicked.connect(self._remove_rows)
        h.addWidget(add)
        h.addWidget(rem)
        h.addStretch()
        cv.addLayout(h)
        self.note = label("", "note")
        self.note.setWordWrap(True)
        cv.addWidget(self.note)
        v.addWidget(c)
        v.addStretch()

        self.timer = QTimer(self, interval=33, timeout=self._tick)
        self.notifier = Notifier()
        self.notifier.changed.connect(self.render, Qt.QueuedConnection)
        engine.listeners.append(self.notifier.changed.emit)
        self._fill_profiles(self.profile["name"])
        self.render()

    # ---------- profile ----------

    def _fill_profiles(self, select: str):
        self._loading = True
        self.pick.clear()
        names = self.profiles.names()
        if select not in names:
            names.append(select)
        self.pick.addItems(names)
        self.pick.setCurrentText(select)
        self._loading = False
        self._show_profile()

    def load_profile(self, name: str):
        if self._loading or not name:
            return
        self.profile = self.profiles.get(name)
        self.settings["gamepad_profile"] = name
        appsettings.save(self.settings)
        self.engine.set_profile(self.profile)
        self._show_profile()

    def _show_profile(self):
        self._loading = True
        p = self.profile
        self.conflict.setCurrentIndex(max(0, self.conflict.findData(p.get("conflict", "deeper"))))
        self.block.setChecked(p.get("block_keys", True))
        self.table.setRowCount(0)
        for b in p["bindings"]:
            self._add_row(b)
        self.btn_delete.setText("Reset" if p["name"] in G.BUILT_IN else "Delete")
        self._loading = False
        self.engine.set_profile(self.profile)
        self._check()

    def _add_row(self, b: dict):
        r = self.table.rowCount()
        self.table.insertRow(r)
        key = QComboBox()
        labels = sorted({k["label"] for k in KEYS.values() if k["label"] != "Fn"})
        if b["key"] not in labels:
            labels.append(b["key"])
        key.addItems(labels)
        key.setCurrentText(b["key"])
        key.currentTextChanged.connect(self._edited)
        target = QComboBox()
        for t in G.TARGETS:
            target.addItem(G.TARGET_NAMES[t], t)
        target.setCurrentIndex(max(0, target.findData(b["target"])))
        target.currentIndexChanged.connect(self._edited)
        spins = []
        for value in (b["deadzone"][0], b["deadzone"][1], b["threshold"]):
            s = QSpinBox()
            s.setRange(0, 95)
            s.setAlignment(Qt.AlignCenter)
            s.setValue(round(value * 100))
            s.valueChanged.connect(self._edited)
            spins.append(s)
        for col, w in enumerate((key, target, *spins)):
            self.table.setCellWidget(r, col, w)
        self.table.setRowHeight(r, 46)

    def _add_key(self):
        self._add_row(G.binding(self._free_key(), "A"))
        self._edited()

    def _remove_rows(self):
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)
        self._edited()

    def _free_key(self) -> str:
        used = {b["key"] for b in self.profile["bindings"]}
        return next((k for k in ("W", "A", "S", "D", "Space", "E", "Q", "R", "F") if k not in used), "Space")

    def _collect(self) -> dict:
        old = {(b["key"], b["target"]): b for b in self.profile["bindings"]}
        bindings = []
        for r in range(self.table.rowCount()):
            key = self.table.cellWidget(r, 0).currentText()
            target = self.table.cellWidget(r, 1).currentData()
            dz_in, dz_out, thr = (self.table.cellWidget(r, c).value() / 100 for c in (2, 3, 4))
            b = copy.deepcopy(old.get((key, target), G.binding(key, target)))
            b.update(key=key, target=target, deadzone=[dz_in, dz_out], threshold=thr)
            bindings.append(b)
        return {**self.profile, "conflict": self.conflict.currentData(), "block_keys": self.block.isChecked(),
                "bindings": bindings}

    def _edited(self, *_):
        if self._loading:
            return
        self.profile = self._collect()
        self.engine.set_profile(self.profile)
        self._check()
        self.note.setText(self.note.text() + ("  " if self.note.text() else "") + "Not saved yet.")

    def _check(self):
        missing = [b["key"] for b in self.profile["bindings"] if G.slot_of(b["key"]) is None]
        dup = {b["key"] for b in self.profile["bindings"]
               if sum(x["key"] == b["key"] for x in self.profile["bindings"]) > 1}
        parts = []
        if missing:
            parts.append(f"Not on this keyboard: {', '.join(missing)}.")
        if dup:
            parts.append(f"Bound more than once: {', '.join(sorted(dup))}.")
        self.note.setText(" ".join(parts))

    def save(self):
        self.profiles.save(self.profile)
        self.note.setText(f"Saved \"{self.profile['name']}\".")
        self._check()

    def save_as(self):
        name, ok = QInputDialog.getText(self, "Save profile", "Profile name:", text=self.profile["name"] + " copy")
        name = name.strip()
        if not ok or not name:
            return
        self.profile = {**self.profile, "name": name}
        self.profiles.save(self.profile)
        self.settings["gamepad_profile"] = name
        appsettings.save(self.settings)
        self._fill_profiles(name)
        self.note.setText(f"Saved \"{name}\".")

    def delete(self):
        name = self.profile["name"]
        self.profiles.delete(name)
        self._fill_profiles(name if name in G.BUILT_IN else "Racing")
        self.load_profile(self.pick.currentText())

    # ---------- controller ----------

    def toggle(self):
        if self.engine.enabled:
            self.engine.set_enabled(False)
        elif not self.engine.set_enabled(True):
            self.render()
            return
        self.render()

    def install_driver(self):
        if vigem.install_driver():
            self.state.setText("The driver installer is open. When it finishes, click Turn on controller.")
        else:
            self.state.setText("The driver installer could not be started.")

    def render(self):
        e = self.engine
        installed = vigem.driver_installed()
        self.btn_driver.setVisible(not installed)
        self.btn_on.setText("Turn off controller" if e.enabled else "Turn on controller")
        self.btn_on.setEnabled(installed or e.enabled)
        if not installed:
            self.state.setText("The ViGEmBus driver is needed for a virtual controller. Install it once "
                               "(Windows asks for admin rights), then turn the controller on.")
        elif e.error:
            self.state.setText(e.error)
        elif e.enabled:
            self.state.setText(f"Controller on · profile {self.profile['name']}")
        else:
            self.state.setText("Controller off. The preview shows what it would send.")

    def _tick(self):
        e = self.engine
        if e.enabled:
            self.view.show_state(e.axes, e.pressed)
            if e.rate:
                self.state.setText(f"Controller on · profile {self.profile['name']} · {e.rate:.0f} updates/s")
        elif self.win is not None:
            depth = {s: min(1.0, self.win.travel[s] / 1000 / G.FULL_MM) for s in self.engine.mapper.slots}
            self.view.show_state(*self.engine.mapper.map(depth))

    def showEvent(self, ev):
        super().showEvent(ev)
        self.render()
        self.timer.start()

    def hideEvent(self, ev):
        self.timer.stop()
        super().hideEvent(ev)
