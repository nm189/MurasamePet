"""对话记录窗口（只读，独立于输入框）。"""

from __future__ import annotations

import html
from datetime import datetime

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QFont, QGuiApplication
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

STYLE = """
QWidget{background:#15151d;color:#e8e8f0;}
QTextBrowser{background:#101018;color:#e8e8f0;border:1px solid #2c2c42;padding:10px;}
QLabel{color:#8a8aa8;font-size:12px;}
QPushButton{background:#2c2c42;color:#dcdcf0;border:1px solid #44445f;
  border-radius:8px;padding:6px 12px;}
QPushButton:hover{background:#3a3a56;}
"""


class HistoryWindow(QWidget):
    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowTitle("对话记录")
        self.setFont(QFont("Microsoft YaHei UI", 9))
        self.setStyleSheet(STYLE)
        self.resize(500, 640)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        layout.addWidget(self.browser, 1)

        row = QHBoxLayout()
        self.count = QLabel("0 条")
        row.addWidget(self.count)
        row.addStretch(1)
        clear = QPushButton("清空")
        clear.clicked.connect(self.clear)
        hide = QPushButton("隐藏")
        hide.clicked.connect(self.hide)
        row.addWidget(clear)
        row.addWidget(hide)
        layout.addLayout(row)

        self._messages: list[tuple[str, str, str]] = []
        self._render()

    # ------------------------------------------------------------------ 内容
    def _add(self, role: str, text: str) -> None:
        if not text:
            return
        self._messages.append((role, text, datetime.now().strftime("%H:%M")))
        if len(self._messages) > 300:
            self._messages = self._messages[-300:]
        self._render()

    def add_user(self, text: str) -> None:
        self._add("user", text)

    def add_assistant(self, text: str) -> None:
        self._add("assistant", text)

    def add_system(self, text: str) -> None:
        self._add("system", text)

    def clear(self) -> None:
        self._messages = []
        self._render()

    def messages(self) -> list[tuple[str, str, str]]:
        return list(self._messages)

    def html(self) -> str:
        if not self._messages:
            return (
                "<div style='color:#6f6f8a;text-align:center;margin-top:40px'>"
                "还没有聊天记录</div>"
            )

        parts: list[str] = []
        for role, text, stamp in self._messages:
            safe = html.escape(text).replace("\n", "<br>")
            if role == "user":
                parts.append(
                    "<table width='100%' cellspacing='0' cellpadding='0'><tr>"
                    "<td align='right'>"
                    f"<span style='color:#7f8aa8;font-size:11px'>{stamp}</span><br>"
                    "<span style='background:#23415f;color:#eaf4ff'>"
                    f"&nbsp;{safe}&nbsp;</span>"
                    "</td></tr></table><br>"
                )
            elif role == "assistant":
                parts.append(
                    "<table width='100%' cellspacing='0' cellpadding='0'><tr>"
                    "<td align='left'>"
                    f"<span style='color:#7f8aa8;font-size:11px'>丛雨 {stamp}</span><br>"
                    "<span style='background:#242436;color:#f0f0f8'>"
                    f"&nbsp;{safe}&nbsp;</span>"
                    "</td></tr></table><br>"
                )
            else:
                parts.append(
                    "<div style='color:#8a8aa8;font-size:12px;margin:6px 0'>"
                    f"— {safe} —</div>"
                )
        return "".join(parts)

    def _render(self) -> None:
        self.browser.setHtml(self.html())
        if self._messages:
            self.browser.verticalScrollBar().setValue(self.browser.verticalScrollBar().maximum())
        self.count.setText(f"{len(self._messages)} 条")

    # ------------------------------------------------------------------ 显示
    def show_near(self, anchor: QRect) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        x = anchor.left() - self.width() - 12
        if x < area.left() + 8:
            x = anchor.right() + 12
        x = max(area.left() + 8, min(x, area.right() - self.width() - 8))
        y = max(area.top() + 8, min(anchor.top(), area.bottom() - self.height() - 8))
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()
