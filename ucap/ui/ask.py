"""Small card in the corner of the screen: an online meeting has begun, record it? Never takes focus."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from .settings_window import _button, _label

WIDTH, MARGIN = 340, 16


class MeetingAsk(QWidget):
    def __init__(self, t, on_yes):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.t = t
        self.title, self.text = _label("", "CardTitle", wrap=True), _label("", wrap=True)
        self.yes = _button("", True, lambda: (self.hide(), on_yes()))
        self.no = _button("", slot=self.hide)
        self.no.setProperty("accent", False)  # gets its dark style from the theme
        card = QFrame()
        card.setObjectName("Ask")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(6)
        lay.addWidget(self.title)
        lay.addWidget(self.text)
        row = QHBoxLayout()
        row.setContentsMargins(0, 6, 0, 0)
        row.addWidget(self.yes)
        row.addWidget(self.no)
        row.addStretch()
        lay.addLayout(row)

    def ask(self, app_name: str) -> None:
        """Stays until it is answered or the meeting is over."""
        self.title.setText(self.t("offer_title", app=app_name))
        self.text.setText(self.t("offer_text"))
        self.yes.setText(self.t("offer_yes"))
        self.no.setText(self.t("offer_no"))
        self.setFixedWidth(WIDTH)
        self.adjustSize()
        area = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(area.right() - self.width() - MARGIN, area.bottom() - self.height() - MARGIN)
        self.show()
        self.raise_()
