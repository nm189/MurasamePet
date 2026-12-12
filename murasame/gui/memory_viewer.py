"""记忆查看器：看长期记忆、未完事项和每日摘要，支持删除/标记完成。"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

STYLE = """
QDialog{background:#181820;color:#e8e8f0;}
QTabWidget::pane{border:1px solid #30304a;top:-1px;}
QTabBar::tab{background:#20202e;color:#b9b9d8;padding:7px 16px;border:1px solid #30304a;border-bottom:none;}
QTabBar::tab:selected{background:#2b2b42;color:#fff;}
QTableWidget{background:#101018;alternate-background-color:#15151f;color:#e8e8f0;
  gridline-color:#26263a;border:1px solid #30304a;selection-background-color:#3a3a58;}
QHeaderView::section{background:#242438;color:#c9c9e6;border:none;padding:6px;}
QLineEdit{background:#101018;color:#eee;border:1px solid #3a3a55;border-radius:8px;padding:7px 10px;}
QPushButton{background:#3a3a58;color:#fff;border:1px solid #55557a;border-radius:8px;padding:7px 14px;}
QPushButton:hover{background:#4a4a70;}
QListWidget{background:#101018;color:#e8e8f0;border:1px solid #30304a;}
QTextBrowser{background:#101018;color:#e8e8f0;border:1px solid #30304a;padding:8px;}
QLabel{color:#9a9ab8;}
"""


class MemoryViewer(QDialog):
    def __init__(self, core, parent=None) -> None:
        super().__init__(parent)
        self.core = core
        self.setWindowTitle("丛雨的记事本")
        self.resize(880, 640)
        self.setFont(QFont("Microsoft YaHei UI", 9))
        self.setStyleSheet(STYLE)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        self._build_memories_tab()
        self._build_loops_tab()
        self._build_summaries_tab()

        bottom = QHBoxLayout()
        self.status = QLabel("")
        bottom.addWidget(self.status)
        bottom.addStretch(1)
        refresh = QPushButton("刷新")
        refresh.clicked.connect(self.refresh)
        close = QPushButton("关闭")
        close.clicked.connect(self.close)
        bottom.addWidget(refresh)
        bottom.addWidget(close)
        layout.addLayout(bottom)

        self.refresh()

    # ------------------------------------------------------------------ 长期记忆
    def _build_memories_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索记忆（内容 / 类型 / 日期）…")
        self.search.textChanged.connect(self._filter_memories)
        delete = QPushButton("删除选中")
        delete.clicked.connect(self._delete_memory)
        row.addWidget(self.search, 1)
        row.addWidget(delete)
        layout.addLayout(row)

        self.memory_table = QTableWidget(0, 5)
        self.memory_table.setHorizontalHeaderLabels(["日期", "类型", "内容", "重要度", "状态"])
        self.memory_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.memory_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.memory_table.verticalHeader().setVisible(False)
        layout.addWidget(self.memory_table)
        self.tabs.addTab(page, "长期记忆")

    def _load_memories(self) -> None:
        records = self.core.memories()
        table = self.memory_table
        table.setRowCount(len(records))
        for row, record in enumerate(records):
            values = [record.date, record.kind, record.text, f"{record.importance:.2f}", record.status]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, record.id)
                table.setItem(row, column, item)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self._filter_memories(self.search.text())

    def _filter_memories(self, text: str) -> None:
        needle = text.strip().lower()
        for row in range(self.memory_table.rowCount()):
            haystack = " ".join(
                self.memory_table.item(row, column).text()
                for column in range(self.memory_table.columnCount())
                if self.memory_table.item(row, column) is not None
            ).lower()
            self.memory_table.setRowHidden(row, bool(needle) and needle not in haystack)

    def _delete_memory(self) -> None:
        row = self.memory_table.currentRow()
        if row < 0:
            return
        item = self.memory_table.item(row, 0)
        text = self.memory_table.item(row, 2).text() if self.memory_table.item(row, 2) else ""
        if QMessageBox.question(self, "删除记忆", f"确定忘掉这条吗？\n\n{text}") != QMessageBox.StandardButton.Yes:
            return
        self.core.forget(item.data(Qt.ItemDataRole.UserRole))
        self.refresh()

    # ------------------------------------------------------------------ 未完事项
    def _build_loops_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.loop_table = QTableWidget(0, 3)
        self.loop_table.setHorizontalHeaderLabels(["状态", "截止", "内容"])
        self.loop_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.loop_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.loop_table.verticalHeader().setVisible(False)
        layout.addWidget(self.loop_table, 1)

        row = QHBoxLayout()
        complete = QPushButton("标记完成")
        complete.clicked.connect(self._complete_loop)
        remove = QPushButton("删除")
        remove.clicked.connect(self._remove_loop)
        row.addWidget(complete)
        row.addWidget(remove)
        row.addStretch(1)
        layout.addLayout(row)
        self.tabs.addTab(page, "未完事项")

    def _load_loops(self) -> None:
        loops = [loop for loop in self.core.loops() if loop.status in ("open", "asked")]
        table = self.loop_table
        table.setRowCount(len(loops))
        for row, loop in enumerate(loops):
            values = [loop.status, loop.due or "", loop.text]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, loop.id)
                table.setItem(row, column, item)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._loop_count = len(loops)

    def _selected_loop(self) -> str | None:
        row = self.loop_table.currentRow()
        if row < 0:
            return None
        item = self.loop_table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _complete_loop(self) -> None:
        loop_id = self._selected_loop()
        if loop_id and self.core.complete_loop(loop_id):
            self.refresh()

    def _remove_loop(self) -> None:
        loop_id = self._selected_loop()
        if not loop_id:
            return
        if QMessageBox.question(self, "删除待办", "确定删除这条未完事项吗？") != QMessageBox.StandardButton.Yes:
            return
        self.core.remove_loop(loop_id)
        self.refresh()

    # ------------------------------------------------------------------ 摘要
    def _build_summaries_tab(self) -> None:
        page = QWidget()
        layout = QHBoxLayout(page)
        self.summary_list = QListWidget()
        self.summary_text = QTextBrowser()
        self.summary_list.currentTextChanged.connect(self._load_summary)
        layout.addWidget(self.summary_list, 1)
        layout.addWidget(self.summary_text, 3)
        self.tabs.addTab(page, "每日摘要")

    def _load_summaries(self) -> None:
        days = self.core.summary_days()
        current = self.summary_list.currentItem()
        selected = current.text() if current else ""
        self.summary_list.blockSignals(True)
        self.summary_list.clear()
        self.summary_list.addItems(days)
        self.summary_list.blockSignals(False)
        if days:
            index = days.index(selected) if selected in days else len(days) - 1
            self.summary_list.setCurrentRow(index)
            self._load_summary(days[index])
        else:
            self.summary_text.setPlainText("（还没有摘要）")

    def _load_summary(self, day: str) -> None:
        text = self.core.read_summary(day)
        try:
            self.summary_text.setMarkdown(text)
        except Exception:
            self.summary_text.setPlainText(text)

    # ------------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        self._load_memories()
        self._load_loops()
        self._load_summaries()
        self.status.setText(
            f"{self.memory_table.rowCount()} 条长期记忆 · "
            f"{getattr(self, '_loop_count', 0)} 条未完事项 · "
            f"{self.summary_list.count()} 篇摘要"
        )
