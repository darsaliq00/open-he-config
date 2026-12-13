"""Light / dark theme choice: follows Windows, or is fixed by the user. Switches open windows live."""

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication

from kbui import theme

from . import appsettings

MODES = {"system": "Same as Windows", "light": "Light", "dark": "Dark"}


class Appearance(QObject):
    changed = Signal()

    def __init__(self, settings: dict):
        super().__init__()
        self.settings = settings
        self.hints = QApplication.styleHints()
        self.hints.colorSchemeChanged.connect(lambda _s: self._restyle())
        self.apply()

    @property
    def mode(self) -> str:
        return self.settings["theme"] if self.settings["theme"] in MODES else "system"

    def set(self, mode: str):
        self.settings["theme"] = mode
        appsettings.save(self.settings)
        self.apply()

    def apply(self):
        # Qt colours the title bar, message boxes and native controls from this
        if self.mode == "system":
            self.hints.unsetColorScheme()
        else:
            self.hints.setColorScheme(Qt.ColorScheme.Dark if self.mode == "dark" else Qt.ColorScheme.Light)
        self._restyle()
        self.changed.emit()

    def _restyle(self):
        old = theme.STYLE
        theme.use(self.mode == "dark" or (self.mode == "system"
                                          and self.hints.colorScheme() == Qt.ColorScheme.Dark))
        if theme.STYLE == old:
            return
        for w in QApplication.topLevelWidgets():
            if w.styleSheet() == old:          # the app's own windows and dialogs
                w.setStyleSheet(theme.STYLE)
                for child in w.findChildren(QObject):
                    if child.isWidgetType():
                        child.update()         # painted widgets read their colours from the theme
