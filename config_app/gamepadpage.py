"""Gamepad page: turn key travel into a virtual Xbox controller (see app/gamepad.py)."""

import copy

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QInputDialog,
                               QPushButton, QSpinBox, QTableWidget, QVBoxLayout, QWidget)

from app import gamepad as G
from app import vigem
from app.layout import RK_KEYS as KEYS
from kbui import theme
from kbui.widgets import card, label, row

from . import appsettings


class PadView(QWidget):
    """A controller drawing that shows which key drives each part, and lights up what the game sees."""

    W, H = 820, 480

    def __init__(self):
        super().__init__()
        self.axes = dict.fromkeys(("LX", "LY", "RX", "RY", "LT", "RT"), 0.0)
        self.pressed: set[str] = set()
        self.keys: dict[str, str] = {}          # controller input -> key label(s) bound to it
        self.setMinimumSize(self.W, self.H)

    def set_bindings(self, bindings: list[dict]):
        keys: dict[str, list[str]] = {}
        for b in bindings:
            keys.setdefault(b["target"], [])
            if b["key"] not in keys[b["target"]]:
                keys[b["target"]].append(b["key"])
        self.keys = {t: " / ".join(k) for t, k in keys.items()}
        self.update()

    def show_state(self, axes, pressed):
        if axes != self.axes or pressed != self.pressed:
            self.axes, self.pressed = dict(axes), set(pressed)
            self.update()

    # ---------- drawing helpers ----------

    def _active(self, target: str) -> bool:
        a = self.axes
        if target in self.pressed:
            return True
        if target in ("LT", "RT"):
            return a[target] > 0.05
        if target[:2] in ("LX", "LY", "RX", "RY"):
            v = a[target[:2]]
            return v > 0.1 if target[2] == "+" else v < -0.1
        return False

    def _chip(self, qp, target: str, x: float, y: float, align: str = "c"):
        """Key label for `target`, anchored at (x, y): c = centred, l = starts at x, r = ends at x."""
        text = self.keys.get(target)
        if not text:
            return
        fm = qp.fontMetrics()
        w, h = fm.horizontalAdvance(text) + 14, 20
        left = x - w / 2 if align == "c" else x if align == "l" else x - w
        rect = QRectF(left, y - h / 2, w, h)
        on = self._active(target)
        qp.setPen(QPen(QColor(theme.ACCENT), 1.2))
        qp.setBrush(QColor(theme.ACCENT) if on else QColor(theme.ACCENT_SOFT))
        qp.drawRoundedRect(rect, 6, 6)
        qp.setPen(QColor("#ffffff" if on else theme.ACCENT))
        qp.drawText(rect, Qt.AlignCenter, text)

    def _part(self, qp, on: bool):
        qp.setPen(QPen(QColor(theme.ACCENT if on else theme.PAD_LINE), 1.4))
        qp.setBrush(QColor(theme.ACCENT) if on else QColor(theme.WELL))

    def _caption(self, qp, rect: QRectF, text: str, on: bool):
        qp.setPen(QColor("#ffffff" if on else theme.MUTED))
        qp.drawText(rect, Qt.AlignCenter, text)

    # ---------- painting ----------

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        f = QFont()
        f.setFamilies(["Segoe UI"])
        f.setPointSizeF(8.5)
        f.setWeight(QFont.DemiBold)
        qp.setFont(f)
        a = self.axes
        k = 1.3                                   # controller scale; key labels keep their own size
        cx, cy = self.width() / 2, 240

        def P(dx, dy):
            return cx + dx * k, cy + dy * k

        # triggers and bumpers, behind the body
        for name, dx, sign in (("LT", -215, -1), ("RT", 125, 1)):
            x, y = P(dx, -175)
            r = QRectF(x, y, 90 * k, 26 * k)
            self._part(qp, False)
            qp.drawRoundedRect(r, 10, 10)
            if a[name] > 0:
                qp.setPen(Qt.NoPen)
                qp.setBrush(QColor(theme.ACCENT))
                qp.drawRoundedRect(QRectF(x, y, r.width() * a[name], r.height()), 10, 10)
            self._caption(qp, r, f"{name} {a[name] * 100:.0f}%", a[name] > 0.5)
            self._chip(qp, name, r.left() - 8 if sign < 0 else r.right() + 8, r.center().y(),
                       "r" if sign < 0 else "l")
        for name, dx, sign in (("LB", -210, -1), ("RB", 110, 1)):
            x, y = P(dx, -139)
            r = QRectF(x, y, 100 * k, 22 * k)
            on = name in self.pressed
            self._part(qp, on)
            qp.drawRoundedRect(r, 10, 10)
            self._caption(qp, r, name, on)
            self._chip(qp, name, r.left() - 8 if sign < 0 else r.right() + 8, r.center().y(),
                       "r" if sign < 0 else "l")

        # body
        body = QPainterPath()
        x, y = P(-210, -110)
        body.addRoundedRect(QRectF(x, y, 420 * k, 160 * k), 70 * k, 70 * k)
        for gdx in (-165, 165):
            grip = QPainterPath()
            grip.addEllipse(QPointF(*P(gdx, 55)), 68 * k, 100 * k)
            body = body.united(grip)
        qp.setPen(QPen(QColor(theme.PAD_LINE), 1.5))
        qp.setBrush(QColor(theme.PAD_BODY))
        qp.drawPath(body)

        def stick(name, x, y, ax, ay, click):
            r = 34 * k
            on = click in self.pressed
            qp.setPen(QPen(QColor(theme.ACCENT if on else theme.PAD_LINE), 2 if on else 1.4))
            qp.setBrush(QColor(theme.WELL))
            qp.drawEllipse(QPointF(x, y), r, r)
            qp.setPen(Qt.NoPen)
            moved = abs(a[ax]) > 0.05 or abs(a[ay]) > 0.05
            qp.setBrush(QColor(theme.ACCENT) if moved or on else QColor(theme.FAINT))
            qp.drawEllipse(QPointF(x + a[ax] * (r - 15), y - a[ay] * (r - 15)), 15, 15)
            self._chip(qp, f"{ay}+", x, y - r - 14)
            self._chip(qp, f"{ay}-", x, y + r + 14)
            self._chip(qp, f"{ax}-", x - r - 8, y, "r")
            self._chip(qp, f"{ax}+", x + r + 8, y, "l")
            side = -1 if name == "L" else 1
            self._chip(qp, click, x + side * (r * 0.75 + 4), y + r * 0.75 + 4, "r" if side < 0 else "l")

        stick("L", *P(-130, -40), "LX", "LY", "LS")
        stick("R", *P(70, 40), "RX", "RY", "RS")

        # d-pad
        dx, dy = P(-70, 40)
        arm, half = 17 * k, 11 * k
        arms = (("UP", 0, -1), ("DOWN", 0, 1), ("LEFT", -1, 0), ("RIGHT", 1, 0))
        for name, ox, oy in sorted(arms, key=lambda t: t[0] in self.pressed):   # held arms drawn on top
            on = name in self.pressed
            self._part(qp, on)
            qp.drawRoundedRect(QRectF(dx + ox * arm - half, dy + oy * arm - half, 2 * half, 2 * half), 4, 4)
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(theme.WELL))
        qp.drawRect(QRectF(dx - half + 1, dy - half + 1, 2 * half - 2, 2 * half - 2))
        reach = arm + half
        self._chip(qp, "UP", dx, dy - reach - 14)
        self._chip(qp, "DOWN", dx, dy + reach + 14)
        self._chip(qp, "LEFT", dx - reach - 6, dy, "r")
        self._chip(qp, "RIGHT", dx + reach + 6, dy, "l")

        # face buttons
        bx, by = P(130, -40)
        gap, br = 30 * k, 14 * k
        for name, ox, oy in (("Y", 0, -1), ("B", 1, 0), ("A", 0, 1), ("X", -1, 0)):
            on = name in self.pressed
            x, y = bx + ox * gap, by + oy * gap
            self._part(qp, on)
            qp.drawEllipse(QPointF(x, y), br, br)
            self._caption(qp, QRectF(x - br, y - br, 2 * br, 2 * br), name, on)
        self._chip(qp, "Y", bx, by - gap - br - 13)
        self._chip(qp, "A", bx, by + gap + br + 13)
        self._chip(qp, "B", bx + gap + br + 6, by, "l")
        self._chip(qp, "X", bx - gap - br - 6, by, "r")

        # view, menu and guide buttons
        small = QFont(f)
        small.setPointSizeF(7.5)
        for name, ddx, text in (("BACK", -40, "View"), ("START", 40, "Menu")):
            on = name in self.pressed
            x, y = P(ddx, -50)
            r = QRectF(x - 19 * k, y, 38 * k, 18 * k)
            self._part(qp, on)
            qp.drawRoundedRect(r, 9, 9)
            qp.setFont(small)
            self._caption(qp, r, text, on)
            qp.setFont(f)
            self._chip(qp, name, x, r.bottom() + 14)
        on = "GUIDE" in self.pressed
        gx, gy = P(0, -82)
        self._part(qp, on)
        qp.drawEllipse(QPointF(gx, gy), 16 * k, 16 * k)
        qp.setFont(small)
        self._caption(qp, QRectF(gx - 20 * k, gy - 16 * k, 40 * k, 32 * k), "Guide", on)
        qp.setFont(f)
        self._chip(qp, "GUIDE", gx, gy - 16 * k - 13)

        # what each stick reads
        qp.setPen(QColor(theme.MUTED))
        qp.drawText(QRectF(0, self.height() - 22, self.width(), 18), Qt.AlignCenter,
                    f"Left stick {a['LX']:+.2f}, {a['LY']:+.2f}    ·    Right stick {a['RX']:+.2f}, {a['RY']:+.2f}"
                    "    ·    Blue labels are your keys; they light up while pressed")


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
        c.setMaximumWidth(900)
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
        c.setMaximumWidth(900)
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
        self.view.set_bindings(p["bindings"])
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
        self.view.set_bindings(self.profile["bindings"])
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
