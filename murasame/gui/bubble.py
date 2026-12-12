"""半透明对话气泡（独立顶层窗口，鼠标穿透，不挡拖拽）。"""

from __future__ import annotations

from PyQt6.QtCore import QRect, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter
from PyQt6.QtWidgets import QWidget

PADDING = 12
MAX_WIDTH = 320


class BubbleWindow(QWidget):
    def __init__(self, duration_ms: int = 6000) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._text = ""
        self._font = QFont("Microsoft YaHei UI", 11)
        self._duration = duration_ms
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def set_duration(self, duration_ms: int) -> None:
        self._duration = max(500, int(duration_ms))

    def show_text(self, text: str, anchor: QRect) -> None:
        self._text = text.strip()
        if not self._text:
            return
        metrics = QFontMetrics(self._font)
        inner = MAX_WIDTH - PADDING * 2
        text_width = metrics.horizontalAdvance(self._text)
        width = min(MAX_WIDTH, max(160, min(text_width, inner) + PADDING * 2 + 16))
        bounds = metrics.boundingRect(
            QRect(0, 0, width - PADDING * 2, 1200),
            int(Qt.TextFlag.TextWordWrap),
            self._text,
        )
        width = min(MAX_WIDTH, max(width, bounds.width() + PADDING * 2 + 8))
        height = bounds.height() + PADDING * 2
        self.resize(width, height)

        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        x = anchor.center().x() - width // 2
        y = anchor.top() - height - 8
        x = max(area.left() + 8, min(x, area.right() - width - 8))
        if y < area.top() + 8:
            y = anchor.bottom() + 8
        self.move(x, y)
        self.show()
        self.raise_()
        self._timer.start(self._duration)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setBrush(QColor(26, 26, 38, 232))
        painter.setPen(QColor(96, 96, 128, 220))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 12, 12)
        painter.setFont(self._font)
        painter.setPen(QColor(244, 244, 250))
        painter.drawText(
            self.rect().adjusted(PADDING, PADDING, -PADDING, -PADDING),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
            self._text,
        )
        painter.end()
