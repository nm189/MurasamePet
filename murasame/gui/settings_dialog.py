"""设置窗口：修改 config.toml，部分选项立即生效。"""

from __future__ import annotations

import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..config import ProactiveSettings, Settings, config_path
from ..config_writer import write
from .outfits import all_outfits

STYLE = """
QDialog{background:#181820;color:#e8e8f0;}
QTabWidget::pane{border:1px solid #30304a;}
QTabBar::tab{background:#20202e;color:#b9b9d8;padding:7px 16px;}
QTabBar::tab:selected{background:#2b2b42;color:#fff;}
QLabel{color:#c9c9e6;}
QLineEdit,QSpinBox,QDoubleSpinBox{background:#101018;color:#eee;border:1px solid #3a3a55;
  border-radius:6px;padding:5px 8px;min-width:240px;}
QCheckBox{color:#e8e8f0;}
QPushButton{background:#3a3a58;color:#fff;border:1px solid #55557a;border-radius:8px;padding:7px 14px;}
QPushButton:hover{background:#4a4a70;}
"""


class SettingsDialog(QDialog):
    history_requested = pyqtSignal()

    def __init__(self, settings: Settings, parent=None, history=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.history = history
        self.result_values: dict = {}
        self.setWindowTitle("丛雨设置")
        self.setFont(QFont("Microsoft YaHei UI", 9))
        self.setStyleSheet(STYLE)
        self.resize(560, 520)

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)

        self._build_llm(tabs)
        self._build_tts(tabs)
        self._build_memory(tabs)
        self._build_proactive(tabs)
        self._build_desktop(tabs)
        self._build_ui(tabs)
        self._build_history(tabs)

        note = QLabel("对话 / 语音 / 记忆改完需要重启桌宠；主动搭话、窗口置顶、气泡时长、空闲动作立即生效。")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # ------------------------------------------------------------------ 页
    @staticmethod
    def _page() -> tuple[QWidget, QFormLayout]:
        page = QWidget()
        form = QFormLayout(page)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return page, form

    def _build_llm(self, tabs: QTabWidget) -> None:
        page, form = self._page()
        llm = self.settings.llm
        self.model = QLineEdit(llm.model)
        self.base_url = QLineEdit(llm.base_url)
        self.temperature = QDoubleSpinBox()
        self.temperature.setRange(0.0, 2.0)
        self.temperature.setSingleStep(0.1)
        self.temperature.setValue(llm.temperature)
        self.max_tokens = QSpinBox()
        self.max_tokens.setRange(50, 4000)
        self.max_tokens.setValue(llm.max_tokens)
        form.addRow("模型", self.model)
        form.addRow("API 地址", self.base_url)
        form.addRow("温度", self.temperature)
        form.addRow("最大 token", self.max_tokens)

        key_set = bool(os.environ.get(llm.api_key_env))
        status = QLabel(
            f"API Key（环境变量 {llm.api_key_env}）：" + ("已设置" if key_set else "未设置")
        )
        status.setStyleSheet("color:#9a9ab8;")
        form.addRow(status)
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("留空保持不变；输入新 Key 会写入用户环境变量")
        form.addRow("修改 API Key", self.api_key)
        tabs.addTab(page, "对话")

    def _build_tts(self, tabs: QTabWidget) -> None:
        page, form = self._page()
        tts = self.settings.tts
        self.tts_enabled = QCheckBox("启用语音")
        self.tts_enabled.setChecked(tts.enabled)
        self.tts_base_url = QLineEdit(tts.base_url)
        self.tts_steps = QSpinBox()
        self.tts_steps.setRange(1, 64)
        self.tts_steps.setValue(tts.sample_steps)
        self.tts_delay = QSpinBox()
        self.tts_delay.setRange(0, 500)
        self.tts_delay.setSuffix(" ms")
        self.tts_delay.setValue(tts.mouth_delay_ms)
        self.tts_warmup = QCheckBox("启动时预合成一句（吃掉首次 60 秒预热）")
        self.tts_warmup.setChecked(tts.warmup)
        self.asr_language = QComboBox()
        self.asr_language.addItem("日语", "ja")
        self.asr_language.addItem("中文", "zh")
        lang_index = self.asr_language.findData(self.settings.asr.language)
        self.asr_language.setCurrentIndex(lang_index if lang_index >= 0 else 0)
        form.addRow(self.tts_enabled)
        form.addRow("GPT-SoVITS 地址", self.tts_base_url)
        form.addRow("采样步数（8 快 / 16 折中 / 32 质量）", self.tts_steps)
        form.addRow("口型延迟补偿", self.tts_delay)
        form.addRow(self.tts_warmup)
        form.addRow("语音输入识别语言", self.asr_language)
        tabs.addTab(page, "语音")

    def _build_memory(self, tabs: QTabWidget) -> None:
        page, form = self._page()
        memory = self.settings.memory
        self.memory_every_turns = QSpinBox()
        self.memory_every_turns.setRange(1, 100)
        self.memory_every_turns.setValue(memory.consolidate_every_turns)
        self.memory_idle = QSpinBox()
        self.memory_idle.setRange(1, 120)
        self.memory_idle.setSuffix(" 分钟")
        self.memory_idle.setValue(memory.consolidate_idle_minutes)
        self.memory_on_start = QCheckBox("启动时补整理")
        self.memory_on_start.setChecked(memory.consolidate_on_start)
        self.memory_on_exit = QCheckBox("退出时后台整理")
        self.memory_on_exit.setChecked(memory.consolidate_on_exit)
        self.memory_max_days = QSpinBox()
        self.memory_max_days.setRange(1, 30)
        self.memory_max_days.setValue(memory.consolidate_max_days)
        form.addRow("每多少轮整理一次", self.memory_every_turns)
        form.addRow("空闲多久后整理", self.memory_idle)
        form.addRow(self.memory_on_start)
        form.addRow(self.memory_on_exit)
        form.addRow("单次最多补几天", self.memory_max_days)
        hint = QLabel("整理只调用 DeepSeek，不启动 Live2D/TTS，不占显存。")
        hint.setStyleSheet("color:#9a9ab8;")
        hint.setWordWrap(True)
        form.addRow(hint)
        tabs.addTab(page, "记忆")

    def _build_proactive(self, tabs: QTabWidget) -> None:
        page, form = self._page()
        proactive = self.settings.proactive
        self.proactive_enabled = QCheckBox("启用主动搭话")
        self.proactive_enabled.setChecked(proactive.enabled)
        self.proactive_eagerness = QSpinBox()
        self.proactive_eagerness.setRange(1, 5)
        self.proactive_eagerness.setValue(proactive.eagerness)
        self.proactive_eagerness.setSuffix("（1 冷淡 / 5 黏人）")
        self._proactive_hint = QLabel()
        self._proactive_hint.setStyleSheet("color:#9a9ab8;")
        self._proactive_hint.setWordWrap(True)
        self.proactive_eagerness.valueChanged.connect(self._update_proactive_hint)
        form.addRow(self.proactive_enabled)
        form.addRow("搭话意向度", self.proactive_eagerness)
        form.addRow(self._proactive_hint)
        self._update_proactive_hint()
        tabs.addTab(page, "主动")

    @staticmethod
    def _fmt_seconds(seconds: int) -> str:
        if seconds < 60:
            return f"{seconds} 秒"
        return f"{seconds / 60:g} 分钟"

    def _update_proactive_hint(self) -> None:
        level = ProactiveSettings(eagerness=self.proactive_eagerness.value())
        idle_lo, idle_hi = level.idle_range()
        cool_lo, cool_hi = level.cooldown_range()
        self._proactive_hint.setText(
            f"当前：空闲 {self._fmt_seconds(idle_lo)}–{self._fmt_seconds(idle_hi)}后主动搭话；"
            f"两次之间随机间隔 {self._fmt_seconds(cool_lo)}–{self._fmt_seconds(cool_hi)}。"
        )

    def _build_desktop(self, tabs: QTabWidget) -> None:
        page, form = self._page()
        desktop = self.settings.desktop
        self.desktop_enabled = QCheckBox("把前台窗口标题/进程作为上下文")
        self.desktop_enabled.setChecked(desktop.enabled)
        self.desktop_title = QSpinBox()
        self.desktop_title.setRange(10, 300)
        self.desktop_title.setValue(desktop.max_title)
        form.addRow(self.desktop_enabled)
        form.addRow("标题最长字符", self.desktop_title)
        tabs.addTab(page, "桌面")

    def _build_ui(self, tabs: QTabWidget) -> None:
        page, form = self._page()
        ui = self.settings.ui
        self.always_on_top = QCheckBox("窗口置顶")
        self.always_on_top.setChecked(ui.always_on_top)
        self.bubble_ms = QSpinBox()
        self.bubble_ms.setRange(1000, 60000)
        self.bubble_ms.setSingleStep(1000)
        self.bubble_ms.setSuffix(" ms")
        self.bubble_ms.setValue(ui.bubble_ms)
        self.scale = QDoubleSpinBox()
        self.scale.setRange(0.4, 2.0)
        self.scale.setSingleStep(0.05)
        self.scale.setDecimals(2)
        self.scale.setSuffix(" ×")
        self.scale.setValue(ui.scale)
        self.outfit = QComboBox()
        for item in all_outfits():
            self.outfit.addItem(item.name, item.id)
        outfit_index = self.outfit.findData(ui.outfit)
        self.outfit.setCurrentIndex(outfit_index if outfit_index >= 0 else 0)
        self.idle_actions = QCheckBox("空闲时偶尔换表情")
        self.idle_actions.setChecked(ui.idle_actions)
        form.addRow(self.always_on_top)
        form.addRow("气泡停留", self.bubble_ms)
        form.addRow("模型缩放（Ctrl+滚轮也可调）", self.scale)
        form.addRow("服装", self.outfit)
        form.addRow(self.idle_actions)
        tabs.addTab(page, "界面")

    def _build_history(self, tabs: QTabWidget) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.history_view = QTextBrowser()
        self.history_view.setStyleSheet(
            "QTextBrowser{background:#101018;color:#e8e8f0;border:1px solid #30304a;padding:8px;}"
        )
        layout.addWidget(self.history_view, 1)
        row = QHBoxLayout()
        refresh = QPushButton("刷新")
        refresh.clicked.connect(self._refresh_history)
        open_window = QPushButton("在独立窗口打开")
        open_window.clicked.connect(self._open_history)
        row.addStretch(1)
        row.addWidget(refresh)
        row.addWidget(open_window)
        layout.addLayout(row)
        tabs.addTab(page, "对话记录")
        self._refresh_history()

    def _refresh_history(self) -> None:
        if self.history is None:
            self.history_view.setPlainText("（没有对话记录）")
            return
        self.history_view.setHtml(self.history.html())
        self.history_view.verticalScrollBar().setValue(
            self.history_view.verticalScrollBar().maximum()
        )

    def _open_history(self) -> None:
        self.history_requested.emit()
        self.close()

    # ------------------------------------------------------------------ 保存
    def _save(self) -> None:
        updates = {
            ("llm", "model"): self.model.text().strip(),
            ("llm", "base_url"): self.base_url.text().strip(),
            ("llm", "temperature"): float(self.temperature.value()),
            ("llm", "max_tokens"): int(self.max_tokens.value()),
            ("tts", "enabled"): self.tts_enabled.isChecked(),
            ("tts", "base_url"): self.tts_base_url.text().strip(),
            ("tts", "sample_steps"): int(self.tts_steps.value()),
            ("tts", "mouth_delay_ms"): int(self.tts_delay.value()),
            ("tts", "warmup"): self.tts_warmup.isChecked(),
            ("asr", "language"): str(self.asr_language.currentData() or "ja"),
            ("memory", "consolidate_every_turns"): int(self.memory_every_turns.value()),
            ("memory", "consolidate_idle_minutes"): int(self.memory_idle.value()),
            ("memory", "consolidate_on_start"): self.memory_on_start.isChecked(),
            ("memory", "consolidate_on_exit"): self.memory_on_exit.isChecked(),
            ("memory", "consolidate_max_days"): int(self.memory_max_days.value()),
            ("proactive", "enabled"): self.proactive_enabled.isChecked(),
            ("proactive", "eagerness"): int(self.proactive_eagerness.value()),
            ("desktop", "enabled"): self.desktop_enabled.isChecked(),
            ("desktop", "max_title"): int(self.desktop_title.value()),
            ("ui", "always_on_top"): self.always_on_top.isChecked(),
            ("ui", "bubble_ms"): int(self.bubble_ms.value()),
            ("ui", "scale"): float(self.scale.value()),
            ("ui", "outfit"): str(self.outfit.currentData() or "school"),
            ("ui", "idle_actions"): self.idle_actions.isChecked(),
        }
        if not updates[("llm", "model")]:
            QMessageBox.warning(self, "设置", "模型名不能为空")
            return
        try:
            write(config_path(), updates)
        except OSError as exc:
            QMessageBox.critical(self, "设置", f"写入失败：{exc}")
            return
        self.result_values = {
            "always_on_top": updates[("ui", "always_on_top")],
            "bubble_ms": updates[("ui", "bubble_ms")],
            "scale": updates[("ui", "scale")],
            "outfit": updates[("ui", "outfit")],
            "idle_actions": updates[("ui", "idle_actions")],
            "proactive": {
                "enabled": updates[("proactive", "enabled")],
                "eagerness": updates[("proactive", "eagerness")],
            },
        }
        new_key = self.api_key.text().strip()
        if new_key:
            self.result_values["api_key"] = new_key
        self.accept()
