"""Light and dark themes for Open HE Config: soft page, cards, blue accent.

Colours are module attributes. Read them as theme.NAME while painting (never copy them at import),
so use() can switch the theme while the app runs.
"""

LIGHT = {
    "PAGE": "#eef0f4", "CARD": "#ffffff", "LINE": "#e3e6ec", "TEXT": "#1f2733", "MUTED": "#5d6776",
    "FAINT": "#9aa3b1", "ACCENT": "#3b82f6", "ACCENT_SOFT": "#e8f0fe", "DANGER": "#e5484d", "OK": "#22a06b",
    "CHIP": "#e7f6ee", "HOVER": "#f7f8fa", "HOVER_LINE": "#c7cdd6", "DISABLED": "#c3c9d2", "BOX_LINE": "#c3c9d2",
    "DANGER_SOFT": "#fdeeee", "DANGER_OFF": "#f3b8ba", "NAV_ON": "#dfe5ee", "NAV_LINE": "#cfd6e1",
    "KEY": "#eef7ff", "KEY_LINE": "#8cc4f0", "KEY_HOVER": "#dcefff",
    "HOLD": "#fde7d3", "HOLD_LINE": "#f39b4a", "HOLD_HOVER": "#fbd5b2", "SCROLL": "#cfd6e1",
    # painted widgets
    "CAP": "#f4f5f7", "CAP_EDGE": "#cdd2da", "CAP_TOP": "#ffffff", "LABEL": "#2b3340", "BED": "#e9f3fb",
    "VALUE_TOP": "#1f9d55", "VALUE_PRESS": "#2563eb", "VALUE_RELEASE": "#ea580c",
    "WELL": "#fafbfc", "TRACK": "#eef1f6", "PAD_BODY": "#eef1f5", "PAD_LINE": "#c9d0da",
}
DARK = {
    "PAGE": "#14171c", "CARD": "#1d2127", "LINE": "#313741", "TEXT": "#e6e9ee", "MUTED": "#a9b2bf",
    "FAINT": "#818b99", "ACCENT": "#4c8df6", "ACCENT_SOFT": "#22344f", "DANGER": "#f26d71", "OK": "#3fc48a",
    "CHIP": "#1b3a2c", "HOVER": "#272c34", "HOVER_LINE": "#4a5361", "DISABLED": "#5a6370", "BOX_LINE": "#59626f",
    "DANGER_SOFT": "#3d2326", "DANGER_OFF": "#6b3a3d", "NAV_ON": "#2f3743", "NAV_LINE": "#46505e",
    "KEY": "#1f2e3f", "KEY_LINE": "#3f6a92", "KEY_HOVER": "#28405a",
    "HOLD": "#40301f", "HOLD_LINE": "#b87332", "HOLD_HOVER": "#523c25", "SCROLL": "#434b57",
    "CAP": "#2a3038", "CAP_EDGE": "#0f1216", "CAP_TOP": "#343b45", "LABEL": "#e6e9ee", "BED": "#181c22",
    "VALUE_TOP": "#5fd699", "VALUE_PRESS": "#8db8ff", "VALUE_RELEASE": "#ffa05c",
    "WELL": "#262b33", "TRACK": "#2a3038", "PAD_BODY": "#2a3038", "PAD_LINE": "#4d5664",
}

_QSS = """
* {{ font-family: "Segoe UI"; font-size: 9.5pt; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {PAGE}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; }}
QFrame#rule {{ background: {LINE}; max-height: 1px; min-height: 1px; border: 0; }}
QFrame#vrule {{ background: {LINE}; max-width: 1px; min-width: 1px; border: 0; }}
QWidget#side {{ background: transparent; }}
QLabel {{ background: transparent; }}
QLabel#device {{ font-size: 13pt; font-weight: 700; }}
QLabel#connected {{ color: {OK}; font-size: 8.5pt; }}
QLabel#disconnected {{ color: {DANGER}; font-size: 8.5pt; }}
QLabel#heading {{ font-size: 11pt; font-weight: 600; }}
QLabel#bigheading {{ font-size: 13pt; font-weight: 700; }}
QLabel#num {{ color: {ACCENT}; font-size: 8pt; }}
QLabel#note {{ color: {FAINT}; font-size: 8.5pt; }}
QLabel#warn {{ color: {DANGER}; font-size: 8.5pt; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#caps {{ color: {FAINT}; font-size: 8pt; }}
QLabel#value {{ color: {TEXT}; font-weight: 600; }}
QLabel#badge {{ background: {ACCENT}; color: white; border-radius: 4px; padding: 1px 5px; font-size: 7.5pt; font-weight: 600; }}
QLabel#chip {{ background: {CHIP}; color: {OK}; border-radius: 4px; padding: 2px 8px; }}
QPushButton {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 8px; padding: 6px 12px; color: {MUTED}; }}
QPushButton:hover {{ color: {TEXT}; border-color: {HOVER_LINE}; background: {HOVER}; }}
QPushButton:disabled {{ color: {DISABLED}; }}
QPushButton#save[dirty="true"] {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QPushButton#danger {{ color: {DANGER}; }}
QPushButton#danger:hover {{ border-color: {DANGER}; background: {DANGER_SOFT}; }}
QPushButton#dangerfill {{ background: {DANGER}; border-color: {DANGER}; color: white; }}
QPushButton#dangerfill:hover {{ background: #d63b40; color: white; }}
QPushButton#dangerfill:disabled {{ background: {DANGER_OFF}; border-color: {DANGER_OFF}; color: white; }}
QTableWidget {{ background: {CARD}; border: 0; border-radius: 12px; gridline-color: {LINE}; selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT}; }}
QTableWidget::item {{ padding: 6px 10px; border-bottom: 1px solid {LINE}; }}
QHeaderView::section {{ background: {CARD}; border: 0; border-bottom: 1px solid {LINE}; padding: 10px; color: {TEXT}; font-weight: 600; }}
QTableWidget QSpinBox {{ min-width: 60px; padding: 2px 6px; margin: 4px 6px; }}
QTableWidget::indicator {{ width: 15px; height: 15px; border: 1px solid {BOX_LINE}; border-radius: 4px; background: {CARD}; }}
QTableWidget::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QPushButton#tab {{ background: transparent; border: 0; border-bottom: 2px solid transparent; border-radius: 0; padding: 8px 12px; color: {TEXT}; letter-spacing: 1px; }}
QPushButton#tab:hover {{ color: {ACCENT}; background: transparent; }}
QPushButton#tab:checked {{ color: {ACCENT}; border-bottom-color: {ACCENT}; }}
QPushButton#pill {{ border-radius: 16px; padding: 7px 18px; color: {TEXT}; letter-spacing: 1px; }}
QPushButton#pill:checked {{ background: {NAV_ON}; border-color: {NAV_LINE}; font-weight: 600; }}
QPushButton#keybtn {{ background: {KEY}; border: 1.5px solid {KEY_LINE}; border-radius: 14px; padding: 6px 10px; color: {TEXT}; }}
QPushButton#keybtn:hover {{ background: {KEY_HOVER}; border-color: {ACCENT}; }}
QPushButton#keybtn:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: white; }}
QPushButton#keyhold {{ background: {HOLD}; border: 1.5px solid {HOLD_LINE}; border-radius: 14px; padding: 6px 10px; color: {TEXT}; }}
QPushButton#keyhold:hover {{ background: {HOLD_HOVER}; }}
QLabel#holdnote {{ color: {MUTED}; font-size: 8.5pt; }}
QPushButton#quick {{ min-width: 120px; padding: 8px 14px; color: {TEXT}; letter-spacing: 1px; border-radius: 4px; }}
QPushButton#axis {{ text-align: left; padding: 8px 12px; }}
QPushButton#axis:checked {{ background: {ACCENT_SOFT}; border-color: {ACCENT}; font-weight: 600; }}
QDoubleSpinBox {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 6px; padding: 3px 4px; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0px; border: 0; image: none; }}
QPushButton#link {{ background: transparent; border: 0; padding: 0; color: {ACCENT}; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#seg {{ padding: 5px 10px; }}
QPushButton#seg:checked {{ color: {ACCENT}; border-color: {ACCENT}; background: {ACCENT_SOFT}; }}
QPushButton#nav {{ text-align: left; padding: 5px 14px; border: 1px solid {LINE}; border-radius: 8px; color: {TEXT}; }}
QPushButton#nav:checked {{ background: {NAV_ON}; border-color: {NAV_LINE}; font-weight: 600; }}
QPushButton#config {{ text-align: left; padding: 9px 12px; border-radius: 8px; color: {TEXT}; }}
QPushButton#config:checked {{ background: {ACCENT_SOFT}; border-color: {ACCENT}; color: {ACCENT}; font-weight: 600; }}
QPushButton#tag {{ border: 0; border-radius: 4px; padding: 2px 6px; font-size: 8pt; font-weight: 600; }}
QComboBox, QSpinBox {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 8px; padding: 5px 8px; min-width: 90px; }}
QComboBox:hover, QSpinBox:hover {{ border-color: {HOVER_LINE}; }}
QComboBox::drop-down {{ border: 0; width: 18px; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid {LINE}; selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT}; outline: 0; }}
QCheckBox {{ color: {MUTED}; spacing: 8px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {BOX_LINE}; border-radius: 4px; background: {CARD}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; border: 2px solid {ACCENT}; width: 12px; height: 12px; margin: -6px 0; border-radius: 8px; }}
QMenu {{ background: {CARD}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item:selected {{ background: {ACCENT_SOFT}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {SCROLL}; min-height: 30px; border-radius: 4px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QDialog {{ background: {CARD}; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px; }}
"""

dark = False


def use(want_dark: bool) -> None:
    """Make every colour here, and STYLE, the light or the dark version."""
    global dark, STYLE
    dark = want_dark
    colours = DARK if want_dark else LIGHT
    globals().update(colours)
    STYLE = _QSS.format(**colours)


use(False)
