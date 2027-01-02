"""Tells the window and tray when GitHub has a newer release (see app/update.py)."""

import threading
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from app import update as U
from app.version import VERSION

from . import appsettings


class Updater(QObject):
    changed = Signal()
    _answer = Signal(str)

    def __init__(self, settings: dict):
        super().__init__()
        self.settings = settings
        self._answer.connect(self._store)
        self.timer = QTimer(self, interval=3600 * 1000, timeout=self.check)
        self.timer.start()
        QTimer.singleShot(5000, self.check)

    @property
    def available(self) -> str:
        """The newer version, or "" when there is none."""
        v = self.settings["update_latest"]
        return v if self.settings["update_check"] and U.newer(v, VERSION) else ""

    def check(self):
        if not U.due(self.settings, time.time(), VERSION):
            return
        self.settings["update_checked"] = time.time()      # also after a failure: try again tomorrow
        appsettings.save(self.settings)

        def work():
            try:
                self._answer.emit(U.latest())
            except (OSError, ValueError):
                pass                                       # offline or GitHub busy

        threading.Thread(target=work, name="update-check", daemon=True).start()

    def _store(self, version: str):
        self.settings["update_latest"] = version
        appsettings.save(self.settings)
        self.changed.emit()

    def set_enabled(self, on: bool):
        self.settings["update_check"] = on
        appsettings.save(self.settings)
        self.changed.emit()
        if on:
            self.check()

    def open_page(self):
        QDesktopServices.openUrl(QUrl(U.PAGE))
