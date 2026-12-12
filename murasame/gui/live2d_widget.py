"""透明无边框的 Live2D 桌宠窗口。"""

from __future__ import annotations

import random
import time
from pathlib import Path
from typing import Callable

import live2d
from PyQt6.QtCore import QPoint, QTimer, Qt
from PyQt6.QtGui import QAction, QGuiApplication
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtWidgets import QMenu

from .presets import ALL_EXPRESSIONS, pick_expression

# 这些表情本身需要张嘴；没有语音时用这个值保持嘴型
_MOUTH_OPEN = {
    "laugh": 0.55,
    "sad_cry": 0.5,
    "surprised_wide": 0.7,
    "angry_soft": 0.25,
    "puzzled": 0.15,
    "sad": 0.1,
}
from .tap import tap_area


class PetWidget(QOpenGLWidget):
    def __init__(
        self,
        model_path: str | Path,
        width: int = 380,
        height: int = 760,
        always_on_top: bool = True,
        scale: float = 1.0,
        expressions: dict[str, list[str | None]] | None = None,
        motions: bool = True,
        blink: bool = True,
    ) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self._base_width = max(80, int(width))
        self._base_height = max(80, int(height))
        self._scale = min(2.0, max(0.4, float(scale)))
        self.resize(
            max(80, int(self._base_width * self._scale)),
            max(80, int(self._base_height * self._scale)),
        )

        self._model_path = Path(model_path)
        self._model = None
        self._emotion = "neutral"
        self._expression: str | None = None
        self._level_provider: Callable[[], float] | None = None
        self._drag_offset: QPoint | None = None
        self._moved = False
        self._press_position: QPoint | None = None
        self._press_area: str | None = None
        self._head_pat_done = False
        self._motion_deadline: float | None = None
        self._debug_expression = 0
        self._idle_enabled = True
        self._expressions = expressions
        self._motions = motions
        self._blink = blink
        self._mouth_base = 0.0

        self.on_input: Callable[[], None] | None = None
        self.on_quit: Callable[[], None] | None = None
        self.on_click: Callable[[], None] | None = None
        self.on_memory: Callable[[], None] | None = None
        self.on_settings: Callable[[], None] | None = None
        self.on_sing: Callable[[], None] | None = None
        self.on_tap: Callable[[str], None] | None = None
        self.on_head_pat: Callable[[], None] | None = None
        self.on_moved: Callable[[], None] | None = None
        self.on_scale_changed: Callable[[float], None] | None = None

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)
        self._center_on_screen()

    # ------------------------------------------------------------------ 初始化
    def initializeGL(self) -> None:
        live2d.glInit()
        model = live2d.Model()
        model.LoadModelJson(str(self._model_path))
        model.SetAutoBreath(True)
        model.SetAutoBlink(self._blink)
        model.Resize(max(1, self.width()), max(1, self.height()))
        self._model = model
        if self._motions:
            self._start_idle()
        self._apply_expression()
        self._timer.start()

    def resizeGL(self, width: int, height: int) -> None:
        if self._model is not None:
            self._model.Resize(max(1, width), max(1, height))

    def paintGL(self) -> None:
        model = self._model
        if model is None:
            return
        live2d.clearBuffer(0.0, 0.0, 0.0, 0.0)
        model.Update()
        if self._motions and self._idle_enabled and model.IsMotionFinished():
            self._start_idle()
        level = self._level_provider() if self._level_provider is not None else 0.0
        if level > 0.02:
            model.SetParamById("ParamMouthOpenY", min(1.0, (level ** 0.5) * 1.9))
        else:
            model.SetParamById("ParamMouthOpenY", self._mouth_base)
        if self._motion_deadline is not None and time.monotonic() > self._motion_deadline:
            self._motion_deadline = None
            self._start_idle()
        model.Draw()

    def _start_idle(self) -> None:
        if self._model is not None and self._motions:
            self._model.StartMotion("Idle", 0, live2d.MotionPriority.IDLE)

    def play_motion(self, group: str) -> None:
        """播放一组动作里的随机一个，4 秒后自动回 Idle。"""

        model = self._model
        if model is None or not self._motions:
            return
        try:
            count = model.GetMotionCount(group)
        except Exception:
            count = 0
        if count <= 0:
            return
        model.StartMotion(group, random.randrange(count), live2d.MotionPriority.FORCE)
        self._motion_deadline = time.monotonic() + 4.0

    # ------------------------------------------------------------------ 表现
    def set_emotion(self, emotion: str, sound: str = "") -> None:
        name = pick_expression(emotion, sound, mapping=self._expressions)
        if emotion == self._emotion and name == self._expression:
            return
        self._emotion = emotion
        self._expression = name
        self._apply_expression()

    def set_state(self, state: str) -> None:
        # 不再有“睡觉”状态；保留接口给旧的 renderer 调用。
        pass

    def set_level_provider(self, provider: Callable[[], float] | None) -> None:
        self._level_provider = provider

    def set_idle_enabled(self, enabled: bool) -> None:
        self._idle_enabled = enabled

    def set_model(
        self,
        path: str | Path,
        expressions: dict[str, list[str | None]] | None,
        motions: bool,
        blink: bool,
    ) -> None:
        """运行中换装：重新加载另一个 model3 并套用它的能力配置。"""

        self.makeCurrent()
        try:
            model = live2d.Model()
            model.LoadModelJson(str(path))
            model.SetAutoBreath(True)
            model.SetAutoBlink(blink)
            model.Resize(max(1, self.width()), max(1, self.height()))
            self._model = model
            self._model_path = Path(path)
            self._expressions = expressions
            self._motions = motions
            self._blink = blink
            self._emotion = "neutral"
            self._expression = None
            self._apply_expression()
            if motions:
                self._start_idle()
        finally:
            self.doneCurrent()
        self.update()

    # ------------------------------------------------------------------ 缩放
    @property
    def scale(self) -> float:
        return self._scale

    def set_scale(self, scale: float) -> None:
        scale = min(2.0, max(0.4, float(scale)))
        if abs(scale - self._scale) < 0.001:
            return
        self._scale = scale
        width = max(80, int(self._base_width * scale))
        height = max(80, int(self._base_height * scale))
        geometry = self.frameGeometry()
        bottom = geometry.bottom()
        center = geometry.center().x()
        self.resize(width, height)
        self.move(center - width // 2, bottom - height)
        if self._model is not None:
            self._model.Resize(width, height)
        self.update()

    def wheelEvent(self, event) -> None:
        if not (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            super().wheelEvent(event)
            return
        position = event.position().toPoint()
        if not self._hit_model(position):
            return
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.set_scale(self._scale * (1.05 ** steps))
            if self.on_scale_changed is not None:
                self.on_scale_changed(self._scale)
            if self.on_moved is not None:
                self.on_moved()
        event.accept()

    # ------------------------------------------------------------------ 命中
    def _hit_model(self, position: QPoint) -> bool:
        """按帧缓冲 alpha 判断点是否落在模型上，透明区域不响应。"""

        try:
            image = self.grabFramebuffer()
        except Exception:
            return True
        if image.isNull():
            return True
        ratio = image.width() / max(1, self.width())
        x = int(position.x() * ratio)
        y = int(position.y() * ratio)
        if x < 0 or y < 0 or x >= image.width() or y >= image.height():
            return False
        return image.pixelColor(x, y).alpha() > 10

    def set_always_on_top(self, enabled: bool) -> None:
        flags = self.windowFlags()
        if enabled:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        position = self.pos()
        self.setWindowFlags(flags)
        self.move(position)
        self.show()

    def _apply_expression(self) -> None:
        model = self._model
        if model is None:
            return
        name = self._expression
        self._mouth_base = _MOUTH_OPEN.get(name or "", 0.0)
        if name:
            model.SetExpression(name)
        else:
            model.ResetExpression()

    def cycle_expression(self) -> str:
        """调试用：依次切换全部表情，方便人工标定。"""

        if self._model is None:
            return ""
        names = self._expression_names()
        name = names[self._debug_expression % len(names)]
        self._debug_expression += 1
        self._expression = name
        if name is None:
            self._model.ResetExpression()
        else:
            self._model.SetExpression(name)
        return name or "neutral"

    def _expression_names(self) -> list[str | None]:
        if self._expressions:
            names = [name for options in self._expressions.values() for name in options if name]
            unique = list(dict.fromkeys(names))
            if unique:
                return unique
        return list(ALL_EXPRESSIONS)

    # ------------------------------------------------------------------ 位置
    def _center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(area.right() - self.width() - 40, area.bottom() - self.height() - 10)

    # ------------------------------------------------------------------ 交互
    def mousePressEvent(self, event) -> None:
        position = event.position().toPoint()
        if event.button() == Qt.MouseButton.LeftButton:
            if not self._hit_model(position):
                return
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._moved = False
            self._press_position = position
            self._press_area = tap_area(position.y() / max(1, self.height()))
            self._head_pat_done = False
        elif event.button() == Qt.MouseButton.RightButton:
            if not self._hit_model(position):
                return
            self._show_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event) -> None:
        position = event.position()
        if self._model is not None:
            self._model.Drag(position.x(), position.y())
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self._moved = True
            if (
                not self._head_pat_done
                and self._press_area == "hair"
                and self._press_position is not None
                and abs(position.x() - self._press_position.x()) > 60
            ):
                self._head_pat_done = True
                if self.on_head_pat is not None:
                    self.on_head_pat()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._drag_offset is None:
                return
            if not self._moved:
                area = tap_area(event.position().y() / max(1, self.height()))
                if self.on_tap is not None:
                    self.on_tap(area)
            elif self.on_moved is not None:
                self.on_moved()
            self._drag_offset = None
            self._press_position = None
            self._press_area = None

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if not self._hit_model(event.position().toPoint()):
            return
        if self.on_input is not None:
            self.on_input()

    def _show_menu(self, position: QPoint) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#20202a;color:#eee;border:1px solid #404055;}"
            "QMenu::item:selected{background:#3a3a55;}"
        )
        input_action = QAction("说话…", menu)
        input_action.triggered.connect(lambda: self.on_input and self.on_input())
        menu.addAction(input_action)

        sing_action = QAction("唱首歌…", menu)
        sing_action.triggered.connect(lambda: self.on_sing and self.on_sing())
        menu.addAction(sing_action)

        memory_action = QAction("记事本…", menu)
        memory_action.triggered.connect(lambda: self.on_memory and self.on_memory())
        menu.addAction(memory_action)

        settings_action = QAction("设置…", menu)
        settings_action.triggered.connect(lambda: self.on_settings and self.on_settings())
        menu.addAction(settings_action)

        debug_action = QAction("调试：下一个表情", menu)
        debug_action.triggered.connect(self.cycle_expression)
        menu.addAction(debug_action)

        menu.addSeparator()
        hide_action = QAction("隐藏", menu)
        hide_action.triggered.connect(self.hide)
        menu.addAction(hide_action)

        quit_action = QAction("退出", menu)
        quit_action.triggered.connect(lambda: self.on_quit and self.on_quit())
        menu.addAction(quit_action)

        menu.exec(position)

    def closeEvent(self, event) -> None:
        if self.on_moved is not None:
            self.on_moved()
        if self.on_quit is not None:
            self.on_quit()
        event.accept()
