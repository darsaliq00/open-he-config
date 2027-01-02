"""Main window of Open HE Config: sidebar (device, onboard configs, sections), keyboard on top, settings below."""

import threading
import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app import protocol as p
from app.kbconfig import ReadError, read_settings, write_keys
from app.layout import RK_KEYS as KEYS, RK_ROWS
from kbui.widgets import card, label, rule

from kbui import theme
from .advanced import AdvancedPanel
from kbui.keycaps import KeycapView
from kbui.lightfx import LightSim
from . import appsettings
from .link import Link, board_key, writes_ok
from .macros import MacroPage
from .custompage import CustomKeyPage
from .panels import LightingPanel, SystemPanel
from .perfpage import PerformancePage

FULL_TRAVEL_UM = 3300
LIVE_INTERVAL = 0.03
PRESSED_UM = 400
LIVE_UM = 100       # show the live travel on keys pressed deeper than 0.1 mm

MACRO_PAGE = -1
KNOB_PAGE = -2
BACKUP_PAGE = -3
AUTO_PAGE = -4
HEALTH_PAGE = -5
STATS_PAGE = -6
GAMEPAD_PAGE = -7
GAME_PAGE = -8

# sidebar sections, in the order RK's web driver shows them, mapped to panel indexes
SECTIONS = [("Light Setting", 2), ("Performance Setting", 0), ("Custom Key", 1), ("Advanced Key", 3),
            ("Macro Management", MACRO_PAGE), ("Game Setup", GAME_PAGE), ("Backup & Presets", BACKUP_PAGE), ("Key Health", HEALTH_PAGE),
            ("Key Stats", STATS_PAGE), ("Gamepad", GAMEPAD_PAGE), ("Auto Switch", AUTO_PAGE), ("Knob", KNOB_PAGE),
            ("System", 4)]


class KeyEater(QObject):
    """Stops key presses from driving the main window (PgDn scrolling, Space clicking buttons, arrows
    changing drop-downs): you press keys here to test them, not to control the app. Number and text
    fields and dialogs still get their keys."""

    TYPES = (QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride)

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, obj, event):
        if event.type() in self.TYPES and QApplication.activeWindow() is self.window:
            macros = getattr(self.window, "macro_page", None)
            if macros and macros.recording and event.type() != QEvent.ShortcutOverride:
                if not event.isAutoRepeat():
                    macros.record_key(event.nativeScanCode(), event.type() == QEvent.KeyPress)
                return True
            focus = QApplication.focusWidget()
            if isinstance(focus, (QAbstractSpinBox, QLineEdit)) or (
                    focus and isinstance(focus.parent(), QAbstractSpinBox)):
                return False
            return True
        return False


class Bridge(QObject):
    """Results from worker threads, delivered on the UI thread."""
    done = Signal(object, object)   # (callback, result or exception)


class ConfigWindow(QMainWindow):
    def __init__(self, icon, link=None):
        super().__init__()
        self.link = link or Link()
        self.app_settings = appsettings.load()   # the app puts its shared copy here
        self.refused: set[str] = set()           # boards the user said no to; asked again next start
        self.gamepad = None      # the app's gamepad engine; while it runs, its readings are shown
        self.settings = None
        self.current: int | None = None       # key whose values the panels show
        self.selection: set[int] = set()     # all selected keys (Ctrl+click adds)
        self.busy = False
        self.travel = [0] * 126
        self._live_on = False   # on while the window is shown; the tray copy reads nothing
        self.history: list[int] = []

        self.setWindowTitle("Open HE Config")
        self.setWindowIcon(icon)
        self.resize(1480, 920)
        self.setMinimumSize(1280, 760)
        self.setStyleSheet(theme.STYLE)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(18)
        side = QScrollArea()             # scrolls only when the window is too short for every section
        side.setWidgetResizable(True)
        side.setFrameShape(QFrame.NoFrame)
        side.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side.setWidget(self._sidebar())
        side.setFixedWidth(298)
        outer.addWidget(side)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        main = QWidget()
        mv = QVBoxLayout(main)
        mv.setContentsMargins(0, 0, 4, 0)
        mv.setSpacing(18)
        mv.addWidget(self._board_card(), 0, Qt.AlignHCenter)
        mv.addWidget(self._lower())
        mv.addStretch()
        self.macro_page = MacroPage(self)
        self.pages = QStackedWidget()
        self.pages.addWidget(main)
        self.pages.addWidget(self.macro_page)
        from .backuppage import BackupPage
        self.backup_page = BackupPage(self)
        self.pages.addWidget(self.backup_page)
        from .healthpage import HealthPage
        self.health_page = HealthPage(self)
        self.pages.addWidget(self.health_page)
        self._page_of = {MACRO_PAGE: 1, BACKUP_PAGE: 2, HEALTH_PAGE: 3}
        scroll.setWidget(self.pages)
        outer.addWidget(scroll, 1)

        self.bridge = Bridge()
        self.bridge.done.connect(lambda cb, result: cb(result))
        self.key_eater = KeyEater(self)
        QApplication.instance().installEventFilter(self.key_eater)

        threading.Thread(target=self._live_loop, name="live-travel", daemon=True).start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self._set_enabled(False)
        self._section(1)
        self._read_once = False

    # ---------- building ----------

    def _sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("side")
        side.setFixedWidth(290)
        v = QVBoxLayout(side)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)

        c, cv = card()
        h = QHBoxLayout()
        self.dev_name = label("Open HE Config", "device")
        h.addWidget(self.dev_name)
        h.addSpacing(6)
        self.dev_state = label("● Not connected", "disconnected")
        h.addWidget(self.dev_state)
        h.addStretch()
        cv.addLayout(h)
        self.dev_info = label("", "note")
        self.dev_info.setWordWrap(True)
        cv.addWidget(self.dev_info)
        self.btn_read = QPushButton("Read from keyboard")
        self.btn_read.clicked.connect(lambda: self.read())
        cv.addWidget(self.btn_read)
        v.addWidget(c)

        c, cv = card()
        h = QHBoxLayout()
        h.addWidget(label("Config List", "bigheading"))
        h.addStretch()
        self.cfg_current = label("", "muted")
        h.addWidget(self.cfg_current)
        cv.addLayout(h)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.cfg_group = QButtonGroup(self)
        for i in range(4):
            b = QPushButton(f"  {i + 1}   Config")
            b.setObjectName("config")
            b.setCheckable(True)
            self.cfg_group.addButton(b, i)
            grid.addWidget(b, i // 2, i % 2)
        self.cfg_group.idClicked.connect(self._switch_config)
        cv.addLayout(grid)
        cv.addWidget(label("Four complete setups stored in the keyboard. Switching takes a second.", "note"))
        cv.itemAt(cv.count() - 1).widget().setWordWrap(True)
        self.btn_rename = QPushButton("Rename this config")
        self.btn_rename.setObjectName("link")
        self.btn_rename.clicked.connect(self._rename_config)
        cv.addWidget(self.btn_rename, 0, Qt.AlignLeft)
        v.addWidget(c)

        c, cv = card()
        cv.setSpacing(4)
        self.nav_group = QButtonGroup(self)
        for i, (name, _) in enumerate(SECTIONS):
            b = QPushButton(name.replace("&", "&&"))   # "&" would mark a shortcut letter
            b.setObjectName("nav")
            b.setCheckable(True)
            self.nav_group.addButton(b, i)
            cv.addWidget(b)
        self.nav_group.idClicked.connect(self._section)
        v.addWidget(c)
        self.side_layout = v
        v.addStretch()
        v.addWidget(label("Settings live in the keyboard and work everywhere, with or without this app. "
                          "Don't edit with the RK web app at the same time: it overwrites keys from its own "
                          "cached copy.", "note"))
        v.itemAt(v.count() - 1).widget().setWordWrap(True)
        return side

    def _board_card(self) -> QWidget:
        c, v = card()
        v.setContentsMargins(22, 18, 22, 18)
        h = QHBoxLayout()
        self.board_title = label("Keys", "heading")
        h.addWidget(self.board_title)
        h.addSpacing(8)
        self.board_hint = label("", "note")
        h.addWidget(self.board_hint)
        h.addStretch()
        for text, fn in (("Select all", self._select_all), ("Clear selection", self._clear_selection)):
            b = QPushButton(text)
            b.setObjectName("link")
            b.clicked.connect(fn)
            h.addWidget(b)
        v.addLayout(h)
        self.board = KeycapView(RK_ROWS)
        self.board.selected.connect(self._clicked)
        self.sim = LightSim(self.board.key_centres())
        self._down: set[int] = set()
        v.addWidget(self.board, 0, Qt.AlignHCenter)
        return c

    def _lower(self) -> QStackedWidget:
        """Below the keyboard: full-width pages for Performance and Custom Key (like RK's web driver),
        and a settings card plus side cards for the other sections."""
        self.panels = [PerformancePage(self), CustomKeyPage(self), LightingPanel(self), AdvancedPanel(self),
                       SystemPanel(self)]
        self.panel_index = 0
        self.travel_card = self.panels[0].travel_card
        self.lower = QStackedWidget()

        classic = QWidget()
        h = QHBoxLayout(classic)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(18)
        c, v = card()
        c.setFixedWidth(400)
        self.stack = QStackedWidget()
        self.stack.setFixedWidth(362)  # keeps long notes wrapping instead of widening the panel
        for panel in self.panels[2:]:
            self.stack.addWidget(panel)
        v.addWidget(self.stack)
        h.addWidget(c, 0, Qt.AlignTop)

        right = QVBoxLayout()
        right.setSpacing(18)
        self.adv_cards = QWidget()
        self.adv_grid = QGridLayout(self.adv_cards)
        self.adv_grid.setContentsMargins(0, 0, 0, 0)
        self.adv_grid.setSpacing(12)
        right.addWidget(self.adv_cards)
        kc, kv = card()
        kv.addWidget(label("Key Test", "heading"))
        self.test_now = label("Press any key…", "muted")
        self.test_now.setWordWrap(True)
        self.test_now.setMinimumHeight(40)
        kv.addWidget(self.test_now)
        kv.addWidget(rule())
        kv.addWidget(label("Recent", "caps"))
        self.test_recent = label("", "muted")
        self.test_recent.setWordWrap(True)
        kv.addWidget(self.test_recent)
        right.addWidget(kc)
        right.addStretch()
        h.addLayout(right, 1)

        self.lower.addWidget(classic)
        self.lower.addWidget(self.panels[0])
        self.lower.addWidget(self.panels[1])
        return self.lower

    @property
    def panel(self):
        return self.panels[self.panel_index]

    def _show_panel(self, index: int):
        self.panel_index = index
        if index < 2:
            self.lower.setCurrentIndex(index + 1)
        else:
            self.lower.setCurrentIndex(0)
            self.stack.setCurrentIndex(index - 2)

    # ---------- helpers for panels ----------

    def run(self, work, callback):
        """Run work(request) on a thread, then callback(result or exception) on the UI thread."""
        if self.busy:
            return
        self.busy = True
        self.refresh()

        def target():
            try:
                result = work(self.link.request)
            except (ReadError, OSError, ValueError) as err:
                result = err
            self.bridge.done.emit(self._finish(callback), result)

        threading.Thread(target=target, name="keyboard-io", daemon=True).start()

    def _finish(self, callback):
        def cb(result):
            self.busy = False
            callback(result)
        return cb

    def ask(self, text: str) -> bool:
        return QMessageBox.question(self, "Open HE Config", text) == QMessageBox.Yes

    def primary_key(self) -> dict | None:
        return (self.settings or {}).get("keys", {}).get(self.current)

    def selected_keys(self) -> list[dict]:
        keys = (self.settings or {}).get("keys", {})
        return [keys[s] for s in sorted(self.selection) if s in keys]

    def slot_of(self, key_id: int) -> int:
        return next(s for s, k in self.settings["keys"].items() if k["id"] == key_id)

    def _has_pending(self) -> bool:
        return any(panel.pending or getattr(panel, "color_pending", None) or getattr(panel, "g_pending", None)
                   for panel in self.panels)

    # ---------- keyboard I/O ----------

    def _live_loop(self):
        """Highlights pressed keys from the firmware's own travel readings."""
        last = [[0] * 63, [0] * 63]
        while True:
            if not self._live_on or self.busy:
                if not self._live_on:
                    time.sleep(0.3)
                self.travel = [0] * 126      # nothing is shown as held while readings pause
                last = [[0] * 63, [0] * 63]
                time.sleep(0.2)
                continue
            pad = self.gamepad
            if pad is not None and pad.running:
                pad.watch = True                 # it reads both pages for us, every third cycle
                self.travel = list(pad.travel)
                last = [[0] * 63, [0] * 63]
                time.sleep(LIVE_INTERVAL)
                continue
            if pad is not None:
                pad.watch = False
            if not self.link.connected and not self.link.open():
                self.travel = [0] * 126
                time.sleep(1.0)
                continue
            for page in (1, 2):
                vals = self.link.diag(p.DIAG_TRAVEL, page)
                if vals:
                    # a key counts only when two readings in a row agree, so a stray reply (another
                    # app polling the keyboard, or a page that arrived late) cannot light up a key
                    prev = last[page - 1]
                    self.travel[(page - 1) * 63:page * 63] = [min(a, b) for a, b in zip(vals, prev)]
                    last[page - 1] = vals
            time.sleep(LIVE_INTERVAL)

    def read(self, force: bool = False):
        if self.busy and not force:
            return
        if not force and self._has_pending() and not self.ask("Discard changes not written to the keyboard?"):
            return
        for panel in self.panels:
            panel.discard()
        self.busy = True
        self.btn_read.setEnabled(False)
        self.dev_info.setText("Reading settings…")

        def work():
            if not self.link.open():
                result = ReadError("keyboard not found")
            else:
                try:
                    result = read_settings(self.link.request)
                except ReadError as err:
                    result = err
            self.bridge.done.emit(self._read_done, result)

        threading.Thread(target=work, name="read", daemon=True).start()

    def _read_done(self, result):
        self.busy = False
        self.btn_read.setEnabled(True)
        if isinstance(result, Exception):
            self.dev_info.setText(f"Could not read settings: {result}. Close the RK web app and try again.")
            self._set_enabled(False)
            self.refresh()
            return
        self.settings = result
        self.dev_name.setText(result["name"])
        self.dev_info.setText(f"SN: {result['serial']}\n{result['firmware']} · protocol {result['protocol']}")
        self._set_enabled(True)
        self.refresh()
        self._check_tested(result)

    def _check_tested(self, result):
        """Boards nobody has tested, or another protocol than 1.0.7: ask once per model before any write."""
        board = board_key(self.link.pid, result["protocol"])
        allow = writes_ok(self.link.pid, result["protocol"], self.app_settings["write_allowed"])
        if not allow and board not in self.refused:
            allow = self.ask(
                f"{result['name']} (USB id {self.link.pid:04X}, protocol {result['protocol']}) has not "
                "been tested with this app; the RK M75 HE and C87 HE with protocol 1.0.7 have.\n\n"
                "Reading is safe. Writing settings might be sent in a format this keyboard does not "
                "expect. A factory reset from the keyboard fixes a bad setting.\n\n"
                "Allow writing settings to this keyboard?")
            if allow:
                self.app_settings["write_allowed"] = [*self.app_settings["write_allowed"], board]
                appsettings.save(self.app_settings)
            else:
                self.refused.add(board)
        self.link.allow_writes = allow
        if not allow:
            self.dev_info.setText(self.dev_info.text() + "\nRead-only: writes are off for this model.")

    def _rename_config(self):
        if not self.settings:
            return
        config = self.settings["system"].get("config", 0) + 1
        names = [*self.app_settings["config_names"], "", "", "", ""]
        name, ok = QInputDialog.getText(self, "Rename config", f"Name for config {config} (up to "
                                        f"{appsettings.NAME_LENGTH} letters, kept on this PC):",
                                        text=names[config - 1])
        if ok:
            appsettings.set_config_name(self.app_settings, config, name)
            appsettings.save(self.app_settings)
            self.refresh()

    def _switch_config(self, index: int):
        if not self.settings or index == self.settings["system"].get("config"):
            return
        if self._has_pending() and not self.ask("Switching config discards changes not written yet. Continue?"):
            self.refresh()
            return
        self.dev_info.setText(f"Switching to config {index + 1}…")

        def work(req):
            req(p.req_set_order(p.ORDER_CONFIG, index))
            # the keyboard reloads and stops answering for a moment
            self.link.close()
            for _ in range(20):
                time.sleep(0.5)
                if self.link.open() and self.link.request(p.req_order(p.ORDER_CONFIG)) is not None:
                    return True
                self.link.close()
            raise ReadError("keyboard did not come back after switching config")

        def done(result):
            if isinstance(result, Exception):
                self.dev_info.setText(f"Switch failed: {result}")
                self.refresh()
            else:
                self.read(force=True)

        self.run(work, done)

    # ---------- selection & sections ----------

    def _clicked(self, slot: int):
        if not self.settings:
            return
        if getattr(self.panel, "toggle_select", False):
            # RK style: clicking a key checks or unchecks it
            if slot in self.selection:
                self.selection.discard(slot)
                if self.current == slot:
                    self.current = min(self.selection) if self.selection else None
            else:
                self.selection.add(slot)
                self.current = slot
        elif QApplication.keyboardModifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
            if slot in self.selection and len(self.selection) > 1:
                self.selection.discard(slot)
                if self.current == slot:
                    self.current = next(iter(self.selection))
            else:
                self.selection.add(slot)
                self.current = slot
        else:
            if self.panel.pending and slot != self.current and not isinstance(self.panel, LightingPanel):
                if not self.ask("Discard changes not written to the keyboard?"):
                    return
                self.panel.discard()
            self.selection = {slot}
            self.current = slot
        self.refresh()

    def _select_all(self):
        if self.settings:
            self.selection = {s for s in self.settings["keys"] if s in KEYS}
            if self.current is None:
                self.current = min(self.selection)
            self.refresh()

    def _clear_selection(self):
        self.selection = set()
        self.current = None
        self.refresh()

    def _section(self, nav_index: int):
        index = SECTIONS[nav_index][1]
        if self.macro_page.recording and index != MACRO_PAGE:
            self.nav_group.button(self._nav_index()).setChecked(True)
            return
        if index in self._page_of:
            self.pages.setCurrentIndex(self._page_of[index])
            self.nav_group.button(nav_index).setChecked(True)
            return
        if index in (KNOB_PAGE, AUTO_PAGE, STATS_PAGE, GAMEPAD_PAGE, GAME_PAGE):   # attached by the app; nothing to show without it
            self.nav_group.button(nav_index).setChecked(True)
            return
        self.pages.setCurrentIndex(0)
        if self.panel_index != index and self.panel.pending:
            if not self.ask("Discard changes not written to the keyboard?"):
                self.nav_group.button(self._nav_index()).setChecked(True)
                return
            self.panel.discard()
        self._show_panel(index)
        self.nav_group.button(nav_index).setChecked(True)
        self.refresh()

    def _nav_index(self) -> int:
        page = self.pages.currentIndex()
        for idx, pg in self._page_of.items():
            if pg == page and page:
                return next(i for i, (_, x) in enumerate(SECTIONS) if x == idx)
        return next(i for i, (_, idx) in enumerate(SECTIONS) if idx == self.panel_index)

    def _set_enabled(self, on: bool):
        self.lower.setEnabled(on)
        for b in (*self.nav_group.buttons(), *self.cfg_group.buttons()):
            b.setEnabled(on)
        for page in (KNOB_PAGE, AUTO_PAGE, STATS_PAGE, GAMEPAD_PAGE):     # these work without the keyboard
            self.nav_group.button(next(i for i, (_, idx) in enumerate(SECTIONS) if idx == page)).setEnabled(True)

    def attach_knob_page(self, page):
        self.attach_page(KNOB_PAGE, page)

    def attach_appearance(self, appearance):
        """Theme picker and support button under the sections; they work without a keyboard."""
        from .appearance import MODES
        box = QComboBox()
        for mode, text in MODES.items():
            box.addItem("Theme: Windows" if mode == "system" else f"Theme: {text}", mode)
        box.setToolTip("Light, dark, or the same as Windows")
        show = lambda: box.setCurrentIndex(box.findData(appearance.mode))
        show()
        box.activated.connect(lambda _: appearance.set(box.currentData()))
        appearance.changed.connect(show)
        c, cv = card()
        h = QHBoxLayout()
        h.addWidget(box, 1)
        from . import support
        self.btn_support = QPushButton("♥ Support")
        self.btn_support.setToolTip("Free and open source. Donations are voluntary; every feature stays free.")
        menu = support.menu(self)
        self.btn_support.clicked.connect(
            lambda: menu.popup(self.btn_support.mapToGlobal(self.btn_support.rect().bottomLeft())))
        h.addWidget(self.btn_support)
        cv.addLayout(h)
        self.side_layout.insertWidget(self.side_layout.count() - 2, c)

    def attach_updater(self, updater):
        """The app's version at the bottom of the sidebar, with a link when a newer one is out."""
        from app.version import VERSION
        self.side_layout.addWidget(label(f"Version {VERSION}", "note"))
        link = QPushButton()
        link.setObjectName("link")
        link.clicked.connect(updater.open_page)
        self.side_layout.addWidget(link, 0, Qt.AlignLeft)

        def show():
            link.setText(f"Version {updater.available} is out: open the download page")
            link.setVisible(bool(updater.available))

        updater.changed.connect(show)
        show()

    def attach_page(self, section: int, page):
        """Pages owned by the app (they keep working from the tray): Knob, Auto Switch."""
        self.pages.addWidget(page)
        self._page_of[section] = self.pages.count() - 1

    # ---------- rendering ----------

    def refresh(self):
        connected = self.link.connected
        self.dev_state.setText("● Connected" if connected else "● Not connected")
        self.dev_state.setObjectName("connected" if connected else "disconnected")
        self.dev_state.style().unpolish(self.dev_state)
        self.dev_state.style().polish(self.dev_state)
        self.btn_read.setEnabled(not self.busy)
        for b in self.cfg_group.buttons():
            b.setEnabled(bool(self.settings) and not self.busy)
        if not self.settings:
            return
        cfg = self.settings["system"].get("config", 0)
        self.cfg_current.setText(f"Current: {cfg + 1}")
        names = [*self.app_settings["config_names"], "", "", "", ""]
        for i, b in enumerate(self.cfg_group.buttons()):
            b.setChecked(i == cfg)
            b.setText(f"  {i + 1}   {names[i] or 'Config'}".replace("&", "&&"))
        if self.backup_page.isVisible():
            self.backup_page.refresh_layout()
        panel = self.panel
        self.board_title.setText(panel.title)
        self.board_hint.setText(panel.hint)
        self.board.set_targets({s: t for s, t in panel.tags().items() if s in KEYS})
        self.board.set_swatches(panel.swatches())
        self.board.set_values(panel.values())
        self.board.set_current(self.current)
        self.board.set_selection(self.selection)
        panel.render()
        self._render_adv_cards()

    def _render_adv_cards(self):
        while self.adv_grid.count():
            w = self.adv_grid.takeAt(0).widget()
            if w:
                w.hide()              # deleteLater runs later; hidden now so old cards never overlap new ones
                w.setParent(None)
                w.deleteLater()
        show = isinstance(self.panel, AdvancedPanel)
        self.adv_cards.setVisible(show)
        if not show:
            return
        keys = self.settings["keys"]
        n = 0
        for slot, k in sorted(keys.items()):
            kind = k.get("mode", {}).get("advanced", "none")
            if kind == "none" or slot not in KEYS:
                continue
            c, v = card()
            c.setFixedWidth(210)
            h = QHBoxLayout()
            h.addWidget(label(KEYS[slot]["label"], "heading"))
            h.addWidget(label(kind, "badge"))
            h.addStretch()
            v.addLayout(h)
            detail = ""
            if kind == "SOCD" and k.get("socd"):
                s = k["socd"]
                a = KEYS.get(self.slot_of(s["key1"]), {}).get("label", "?")
                b = KEYS.get(self.slot_of(s["key2"]), {}).get("label", "?")
                detail = f"{a}  ⇄  {b}"
            v.addWidget(label(detail or p.keycode_name(k["id"]), "muted"))
            row = QHBoxLayout()
            edit = QPushButton("Edit")
            edit.clicked.connect(lambda _=False, s=slot: self._clicked(s))
            delete = QPushButton("Delete")
            delete.setObjectName("danger")
            delete.clicked.connect(lambda _=False, key=k: self._delete_advanced(key))
            delete.setEnabled(not self.busy)
            row.addWidget(edit)
            row.addWidget(delete)
            v.addLayout(row)
            self.adv_grid.addWidget(c, n // 3, n % 3)
            n += 1
        if n == 0:
            c, v = card()
            v.addWidget(label("No advanced keys yet. Click a key and pick a function.", "muted"))
            self.adv_grid.addWidget(c, 0, 0)

    def _delete_advanced(self, key: dict):
        label_ = KEYS[self.slot_of(key["id"])]["label"]
        if not self.ask(f"Remove the {key['mode']['advanced']} function from {label_}?"):
            return

        def done(result):
            if isinstance(result, Exception):
                self.dev_info.setText(f"Delete failed: {result}")
            else:
                for k in result:
                    self.settings["keys"][self.slot_of(k["id"])] = k
                self.panels[3].discard()
            self.refresh()

        self.run(lambda req: write_keys(req, [key], {"clear_advanced": True}), done)

    def _tick(self):
        now = time.monotonic()
        down = {s for s in KEYS if self.travel[s] > PRESSED_UM}
        for s in down - self._down:
            self.sim.press(s, now)
            self.history = ([s] + [x for x in self.history if x != s])[:14]
        if down != self._down:
            self.test_now.setText("   ".join(KEYS[s]["label"] for s in sorted(down)) or "Press any key…")
            self.test_recent.setText("   ".join(KEYS[s]["label"] for s in self.history))
        self._down = down
        lighting = self.settings and isinstance(self.panel, LightingPanel)
        if lighting:
            panel = self.panel
            light = panel.light()
            self.board.set_leds(self.sim.frame(now, panel.style_for(light["mode"]), light, panel.preview_colors()))
        elif self.board.leds:
            self.board.set_leds({})
        depth = {} if lighting else {s: min(1.0, self.travel[s] / FULL_TRAVEL_UM) for s in KEYS if self.travel[s] > 10}
        self.board.set_depth(depth)
        self.board.set_live({} if lighting else {s: self.travel[s] / 1000 for s in KEYS if self.travel[s] > LIVE_UM})
        self._travel_test(down)
        connected = self.link.connected
        if connected != getattr(self, "_connected", None):
            self._connected = connected
            self.refresh()

    def _travel_test(self, down: set[int]):
        """Travel Test card: the deepest pressed key, else the last one pressed (springing back)."""
        if not self.travel_card.on:
            return
        slot = max(down, key=lambda s: self.travel[s]) if down else (self.history[0] if self.history else None)
        if slot is None:
            self.travel_card.show_key(None, 0.0)
            return
        actuation = None
        k = (self.settings or {}).get("keys", {}).get(slot)
        if k:
            touch = k.get("mode", {}).get("touch")
            actuation = self.settings["global"]["actuation_mm"] if touch == "global" else k.get("actuation")
        self.travel_card.show_key(KEYS[slot]["label"], self.travel[slot] / 1000, actuation)

    # ---------- window ----------

    def showEvent(self, e):
        self._live_on = True
        self.timer.start(33)
        if not self._read_once:
            self._read_once = True
            QTimer.singleShot(0, self.read)
        super().showEvent(e)

    def hideEvent(self, e):
        self._live_on = False
        self.timer.stop()
        super().hideEvent(e)

    def closeEvent(self, e):
        if self.macro_page.recording:
            self.macro_page._toggle_recording()
        if self.panels[4].calibrating and not self.ask("Calibration is still running. Quit anyway? "
                                                         "Finish calibration first if you can."):
            e.ignore()
            return
        if self._has_pending() and not self.ask("Quit without writing your changes to the keyboard?"):
            e.ignore()
            return
        self._live_on = False
        self.link.close()
        e.accept()
