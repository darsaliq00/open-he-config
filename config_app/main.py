"""Entry point of Open HE Config, the RK keyboard settings app.

One copy runs at a time; starting it again shows the running window. Closing the window can keep
the app in the tray, where it remaps the volume knob (see app/knob.py) and, when Gamepad mode is on,
keeps driving the virtual controller; otherwise it reads nothing from the keyboard. `--tray` starts it hidden (used by "Start with Windows").
"""

import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QSystemTrayIcon, QVBoxLayout

from app.knob import KnobRemapper

from . import appsettings, support
from .appearance import MODES, Appearance
from .autoswitchpage import AutoSwitcher, AutoSwitchPage
from .knobpage import KnobPage
from .statspage import StatsPage
from .updater import Updater

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
INSTANCE = "OpenHEConfig.SingleInstance"


class CloseToTray(QObject):
    """Turns the window's close button into "hide to tray" while the tray option is on."""

    def __init__(self, window, settings):
        super().__init__(window)
        self.window, self.settings = window, settings
        self.quitting = False

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Close and not self.quitting and self.settings["tray_on_close"]:
            event.ignore()
            self.window.hide()
            return True
        return False


def main():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.CreateMutexW(None, False, INSTANCE)   # the installer checks this name
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OpenHEConfig.App")

    app = QApplication(sys.argv)
    app.setApplicationName("Open HE Config")
    app.setQuitOnLastWindowClosed(False)

    # second launch: wake the running copy (two copies polling the keyboard confuse each other)
    probe = QLocalSocket()
    probe.connectToServer(INSTANCE)
    if probe.waitForConnected(300):
        probe.write(b"show")
        probe.waitForBytesWritten(300)
        return
    QLocalServer.removeServer(INSTANCE)
    server = QLocalServer()
    server.listen(INSTANCE)

    icon = QIcon(str(ROOT / "assets" / "icon.png"))
    app.setWindowIcon(icon)
    settings = appsettings.load()
    appearance = Appearance(settings)
    remapper = KnobRemapper()
    switcher = AutoSwitcher(settings)
    updater = Updater(settings)
    from app.keystats import KeyCounter
    from app.paths import data_dir
    counter = KeyCounter(data_dir() / "key_stats.json")
    if settings["key_stats"]:
        counter.start()
    remapper.configure(settings["knob_turn"], settings["knob_press"])

    # gamepad mode: one keyboard link shared with the window, so their requests never cross
    import threading

    from app import gamepad as G
    from app import vigem
    from app.blocker import KeyBlocker

    from .link import Link
    link = Link()
    profiles = G.Profiles(data_dir() / "gamepad")
    pad_engine = G.Engine(link, vigem.Pad())
    pad_engine.blocker = KeyBlocker(lambda: threading.Thread(target=pad_engine.set_enabled, args=(False,),
                                                             daemon=True).start())
    pad_engine.set_profile(profiles.get(settings["gamepad_profile"]))

    holder = {"window": None, "closer": None}

    def window():
        """The settings window is built on first use, so a copy started in the tray stays small."""
        if holder["window"] is None:
            from .window import ConfigWindow   # imported late: it reads the keyboard's layout
            w = _pick_window(icon, link)
            if isinstance(w, ConfigWindow):
                w.app_settings = settings
                w.attach_appearance(appearance)
                w.attach_updater(updater)
                w.attach_knob_page(KnobPage(remapper, settings, updater))
                from .gamepadpage import GamepadPage
                from .window import GAMEPAD_PAGE
                w.gamepad = pad_engine
                w.attach_page(GAMEPAD_PAGE, GamepadPage(pad_engine, profiles, settings, w))
                from .window import AUTO_PAGE
                w.attach_page(AUTO_PAGE, AutoSwitchPage(switcher, settings))
                from .gamesetuppage import GameSetupPage
                from .window import GAME_PAGE
                w.attach_page(GAME_PAGE, GameSetupPage(w, switcher, settings))
                from .window import STATS_PAGE
                w.attach_page(STATS_PAGE, StatsPage(counter, settings))
                # the keyboard restarts its link when the config changes; read it again if shown
                switcher.switched.connect(lambda _c, w=w: w.isVisible() and (w.link.close(), w.read(force=True)),
                                          Qt.QueuedConnection)
            holder["closer"] = CloseToTray(w, settings)
            w.installEventFilter(holder["closer"])
            holder["window"] = w
        return holder["window"]

    def show_window():
        w = window()
        w.showNormal()
        w.raise_()
        w.activateWindow()

    def knob_dialog():
        dlg = QDialog(holder["window"])
        dlg.setWindowTitle("Knob")
        dlg.setWindowIcon(icon)
        from kbui import theme
        dlg.setStyleSheet(theme.STYLE)
        QVBoxLayout(dlg).addWidget(KnobPage(remapper, settings, updater))
        dlg.exec()

    def quit_app():
        w, closer = holder["window"], holder["closer"]
        if w is not None:
            closer.quitting = True
            if not w.close():   # the window may still ask about unsaved changes
                closer.quitting = False
                return
        pad_engine.set_enabled(False)
        remapper.stop()
        counter.stop()
        tray.hide()
        app.quit()

    tray = QSystemTrayIcon(icon)
    tray.setToolTip("Open HE Config")
    clicked = {"do": None}      # what a click on the newest tray message does

    def notify(text, do=None):
        clicked["do"] = do
        tray.showMessage("Open HE Config", text)

    tray.messageClicked.connect(lambda: clicked["do"] and clicked["do"]())

    def socd_warning(game, config, offer):
        text = f"{game} kicks for SOCD, and {appsettings.config_name(settings, config)} has it on. "
        if offer:
            notify(text + f"Click here to switch to {appsettings.config_name(settings, offer)}.",
                   lambda: switcher.switch(offer))
        else:
            notify(text + "Click here to open the app and remove it.", show_window)

    switcher.socd_found.connect(socd_warning)

    def update_notice():
        version = updater.available
        if version and settings["update_told"] != version:
            settings["update_told"] = version
            appsettings.save(settings)
            notify(f"Version {version} is out. Click here to open the download page.", updater.open_page)

    updater.changed.connect(update_notice)
    menu = QMenu()
    pad_action = QAction("Gamepad controller", menu, checkable=True)

    def pad_toggle(on):
        if on and not pad_engine.set_enabled(True):
            notify(pad_engine.error or "The controller could not start.")
        elif not on:
            pad_engine.set_enabled(False)
        pad_action.setChecked(pad_engine.enabled)

    pad_action.triggered.connect(pad_toggle)
    menu.aboutToShow.connect(lambda: pad_action.setChecked(pad_engine.enabled))
    for text, fn in (("Open", show_window), ("Knob…", knob_dialog), ("pad", None), (None, None), ("Quit", quit_app)):
        if text is None:
            menu.addSeparator()
            continue
        if text == "pad":
            menu.addAction(pad_action)
            continue
        act = QAction(text, menu)
        act.triggered.connect(fn)
        menu.addAction(act)
    theme_menu = QMenu("Theme", menu)
    theme_group = QActionGroup(theme_menu)
    for mode, text in MODES.items():
        act = theme_group.addAction(QAction(text, theme_menu, checkable=True))
        act.setData(mode)
        act.triggered.connect(lambda _=False, mode=mode: appearance.set(mode))
        theme_menu.addAction(act)
    menu.insertMenu(menu.actions()[-2], theme_menu)        # above the separator and Quit
    menu.insertMenu(menu.actions()[-2], support.menu(menu))
    config_menu = QMenu("Keyboard config", menu)
    config_actions = []
    for i in range(1, 5):
        act = config_menu.addAction("")
        act.triggered.connect(lambda _=False, i=i: switch_from_tray(i))
        config_actions.append(act)

    def switch_from_tray(config):
        w = holder["window"]
        if w is not None and getattr(w, "busy", False):
            notify("The keyboard is busy. Try again in a moment.")
            return
        switcher.switch(config)

    menu.insertMenu(menu.actions()[1], config_menu)
    menu.aboutToShow.connect(lambda: [a.setText(appsettings.config_name(settings, i).replace("&", "&&"))
                                      for i, a in enumerate(config_actions, 1)])
    menu.aboutToShow.connect(lambda: [a.setChecked(a.data() == appearance.mode) for a in theme_group.actions()])
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: show_window() if reason in (
        QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
    tray.show()
    server.newConnection.connect(lambda: (server.nextPendingConnection(), show_window()))

    if "--tray" not in sys.argv:
        show_window()
    code = app.exec()
    pad_engine.set_enabled(False)
    remapper.stop()
    counter.stop()
    sys.exit(code)


def _pick_window(icon, link):
    """HE boards get the full window; a non-HE RK board (VID 0x258A) gets the classic one."""
    if "--classic" in sys.argv:
        from rk_classic.window import ClassicWindow
        return ClassicWindow(icon)
    from app.device import find
    if not find():
        from rk_classic.link import connected
        if connected():
            from rk_classic.window import ClassicWindow
            return ClassicWindow(icon)
    from .window import ConfigWindow
    return ConfigWindow(icon, link)
