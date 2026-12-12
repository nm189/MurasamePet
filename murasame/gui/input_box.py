"""输入框：无边框小窗，回车发送，Esc 关闭；带语音输入。"""

from __future__ import annotations

from PyQt6.QtCore import QRect, Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QPushButton, QWidget

STYLE = """
QLineEdit{background:#1e1e2a;color:#f2f2f7;border:1px solid #5a5a78;
  border-radius:10px;padding:10px 14px;font-size:15px;
  selection-background-color:#4a4a70;}
QLineEdit:focus{border:1px solid #9a9ac8;}
QComboBox{background:#262636;color:#e8e8f0;border:1px solid #5a5a78;
  border-radius:10px;padding:6px 8px;font-size:13px;}
QComboBox QAbstractItemView{background:#1e1e2a;color:#e8e8f0;selection-background-color:#4a4a70;}
QPushButton{background:#2f6f52;color:#fff;border:1px solid #3f8f6a;
  border-radius:10px;padding:9px 12px;font-size:13px;}
QPushButton:hover{background:#3a8a66;}
QPushButton#recording{background:#8a3a3a;border-color:#b05a5a;}
"""


class InputWindow(QWidget):
    submitted = pyqtSignal(str)
    mic_clicked = pyqtSignal()

    def __init__(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("和丛雨说话")
        self.resize(520, 58)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText("想对本座说什么？（回车发送，Esc 取消）")
        self.edit.returnPressed.connect(self._submit)

        self.language = QComboBox(self)
        self.language.addItem("日", "ja")
        self.language.addItem("中", "zh")
        self.language.setToolTip("语音识别语言")

        self.mic = QPushButton("🎤", self)
        self.mic.setToolTip("点一下开始录音，再点一下结束并识别")
        self.mic.clicked.connect(self.mic_clicked.emit)

        for widget in (self.edit, self.language, self.mic):
            widget.setStyleSheet(STYLE)
        layout.addWidget(self.edit, 1)
        layout.addWidget(self.language)
        layout.addWidget(self.mic)

    # ------------------------------------------------------------------ 显示
    def open_near(self, anchor: QRect) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        x = anchor.center().x() - self.width() // 2
        y = anchor.bottom() - self.height() - 24
        x = max(area.left() + 8, min(x, area.right() - self.width() - 8))
        y = max(area.top() + 8, min(y, area.bottom() - self.height() - 8))
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()
        self.edit.selectAll()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ 状态
    def set_input(self, text: str) -> None:
        self.edit.setText(text)
        self.edit.setFocus()
        self.edit.setCursorPosition(len(text))

    def set_placeholder(self, text: str) -> None:
        self.edit.setPlaceholderText(text)

    def set_mic_recording(self, recording: bool) -> None:
        self.mic.setText("■" if recording else "🎤")
        self.mic.setObjectName("recording" if recording else "")
        self.mic.style().unpolish(self.mic)
        self.mic.style().polish(self.mic)

    def asr_language(self) -> str:
        return str(self.language.currentData() or "ja")

    def set_language(self, language: str) -> None:
        index = self.language.findData(language)
        if index >= 0:
            self.language.setCurrentIndex(index)

    def _submit(self) -> None:
        text = self.edit.text().strip()
        if not text:
            self.hide()
            return
        self.edit.clear()
        self.hide()
        self.submitted.emit(text)
