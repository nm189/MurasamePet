"""点歌窗口。"""

from __future__ import annotations

import random

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)

from ..music import Song

STYLE = """
QDialog{background:#181820;color:#e8e8f0;}
QListWidget{background:#101018;color:#e8e8f0;border:1px solid #30304a;font-size:14px;}
QListWidget::item{padding:8px;}
QListWidget::item:selected{background:#3a3a58;}
QLabel{color:#9a9ab8;}
QPushButton{background:#3a3a58;color:#fff;border:1px solid #55557a;border-radius:8px;padding:7px 14px;}
QPushButton:hover{background:#4a4a70;}
QPushButton#primary{background:#2f6f52;border-color:#3f8f6a;}
"""


class SongPicker(QDialog):
    def __init__(self, songs: list[Song], parent=None) -> None:
        super().__init__(parent)
        self.songs = songs
        self.selected: Song | None = None
        self.setWindowTitle("点歌")
        self.setFont(QFont("Microsoft YaHei UI", 9))
        self.setStyleSheet(STYLE)
        self.resize(420, 460)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"共 {len(songs)} 首："))
        self.list = QListWidget()
        for song in songs:
            self.list.addItem(song.display())
        if songs:
            self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _item: self._pick())
        layout.addWidget(self.list, 1)

        row = QHBoxLayout()
        random_button = QPushButton("随机一首")
        random_button.clicked.connect(self._pick_random)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        sing = QPushButton("唱这首")
        sing.setObjectName("primary")
        sing.clicked.connect(self._pick)
        row.addWidget(random_button)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(sing)
        layout.addLayout(row)

    def _pick(self) -> None:
        row = self.list.currentRow()
        if row < 0 or row >= len(self.songs):
            return
        self.selected = self.songs[row]
        self.accept()

    def _pick_random(self) -> None:
        if not self.songs:
            return
        self.selected = random.choice(self.songs)
        self.accept()
