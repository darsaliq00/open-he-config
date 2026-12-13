"""Voluntary donations: Cashfree for India (UPI, Indian cards), Buy Me a Coffee elsewhere."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMenu

INDIA_URL = "https://payments.cashfree.com/forms/supportdoorman"
COFFEE_URL = "https://buymeacoffee.com/darsaliq00"
CHOICES = (("India: UPI, cards, netbanking (Cashfree)", INDIA_URL),
           ("Other countries: Buy Me a Coffee", COFFEE_URL))


def menu(parent, title: str = "Support this project") -> QMenu:
    """Menu whose entries open the donation page in the browser."""
    m = QMenu(title, parent)
    for text, url in CHOICES:
        m.addAction(text).triggered.connect(lambda _=False, url=url: QDesktopServices.openUrl(QUrl(url)))
    return m
