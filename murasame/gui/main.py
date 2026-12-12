"""GUI 入口：透明桌宠窗口 + 气泡 + 输入框 + 托盘。"""

from __future__ import annotations

import os
import random
import subprocess
import sys
import time
from pathlib import Path

import live2d
from PyQt6.QtCore import QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
    QSurfaceFormat,
)
from PyQt6.QtWidgets import QApplication, QDialog, QMenu, QMessageBox, QSystemTrayIcon

from ..app import MurasameApp
from ..asr import Recorder
from ..config import ProactiveSettings, Settings, config_path
from ..config_writer import write
from ..idle import seconds_since_input
from ..llm.deepseek import DeepSeekBackend
from ..llm.mock import MockBackend
from ..music import Song, discover
from ..secrets import set_user_env
from ..proactive import ProactiveScheduler
from ..state import PetState
from ..voice.gpt_sovits import GPTSoVITSClient
from ..voice.manifest import RefTable
from ..voice.playback import make_player
from ..voice.sfx import SfxBank, SfxPlayer
from ..voice.singer import Singer
from ..voice.speaker import Speaker
from .asr_worker import AsrWorker
from .bubble import BubbleWindow
from .history_window import HistoryWindow
from .input_box import InputWindow
from .live2d_widget import PetWidget
from .memory_viewer import MemoryViewer
from .outfits import all_outfits, get_outfit
from .renderer import GuiRenderer
from .settings_dialog import SettingsDialog
from .song_picker import SongPicker
from .state import load_position, save_position
from .tap import HEAD_PAT_HINT, TAP_HINT, TAP_MOTION
from .worker import HintWorker, MemoryWorker, TurnWorker

MENU_STYLE = (
    "QMenu{background:#20202a;color:#eee;border:1px solid #404055;padding:4px;}"
    "QMenu::item{padding:6px 18px;}"
    "QMenu::item:selected{background:#3a3a55;}"
)


class SingBridge(QObject):
    line = pyqtSignal(str)
    finished = pyqtSignal()
    failed = pyqtSignal(str)


def _icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor(126, 206, 168))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(4, 4, 56, 56)
    painter.setPen(QColor(18, 40, 30))
    painter.setFont(QFont("Microsoft YaHei UI", 30, QFont.Weight.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "雨")
    painter.end()
    return QIcon(pixmap)


def run(
    settings: Settings,
    backend,
    initial_text: str | None = None,
    sing: str | None = None,
    show_settings: bool = False,
    reset_position: bool = False,
    show_history: bool = False,
) -> int:
    live2d.init()
    surface = QSurfaceFormat()
    surface.setAlphaBufferSize(8)
    QSurfaceFormat.setDefaultFormat(surface)

    app = QApplication([sys.argv[0]])
    app.setApplicationName("Murasame")
    app.setQuitOnLastWindowClosed(False)

    if not settings.ui.model.exists():
        QMessageBox.critical(None, "缺少模型", f"找不到 Live2D 模型：\n{settings.ui.model}")
        return 2

    outfit = get_outfit(settings.ui.outfit)
    widget = PetWidget(
        outfit.model,
        width=settings.ui.width,
        height=settings.ui.height,
        always_on_top=settings.ui.always_on_top,
        scale=settings.ui.scale,
        expressions=outfit.expressions,
        motions=outfit.motions,
        blink=outfit.blink,
    )
    state_root = settings.memory.data_dir
    saved = load_position(state_root)
    if saved is not None and not reset_position:
        x, y = saved
        screen = QGuiApplication.screenAt(QPoint(x, y)) or QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left(), min(x, area.right() - widget.width()))
            y = max(area.top(), min(y, area.bottom() - widget.height()))
        widget.move(QPoint(x, y))

    bubble = BubbleWindow(settings.ui.bubble_ms)
    input_box = InputWindow()
    input_box.set_language(settings.asr.language)
    history = HistoryWindow()
    renderer = GuiRenderer()

    sfx_player = None
    sfx_manifest = settings.tts.manifest.parent / "sfx" / "manifest.json"
    if sfx_manifest.exists():
        try:
            sfx_player = SfxPlayer(SfxBank.load(sfx_manifest))
        except Exception as exc:
            print(f"音效未启用：{exc}", file=sys.stderr)

    speaker = None
    if settings.tts.enabled:
        try:
            refs = RefTable.load(settings.tts.manifest)
            client = GPTSoVITSClient(
                settings.tts.base_url,
                refs,
                settings.tts.timeout,
                sample_steps=settings.tts.sample_steps,
                text_split=settings.tts.text_split,
                cache_dir=settings.memory.data_dir / "tts_cache",
                rotate_refs=settings.tts.rotate_refs,
            )
            speaker = Speaker(
                client,
                make_player(),
                on_error=lambda sentence, exc: print(f"[TTS] {exc}", file=sys.stderr),
                warmup_text="テスト" if settings.tts.warmup else None,
                mouth_delay_ms=settings.tts.mouth_delay_ms,
            )
            print(f"TTS 已启用：{len(refs)} 条参考音 @ {settings.tts.base_url}")
            speaker.start()
        except Exception as exc:
            print(f"TTS 未启用：{exc}", file=sys.stderr)

    core = MurasameApp(settings, backend, renderer, speaker=speaker, sfx_player=sfx_player)

    viewer = {"window": None}
    runtime = {"idle_actions": settings.ui.idle_actions}

    def switch_outfit(outfit_id: str) -> None:
        target = get_outfit(outfit_id)
        widget.set_model(target.model, target.expressions, target.motions, target.blink)
        try:
            write(config_path(), {("ui", "outfit"): target.id})
        except OSError:
            pass
        bubble.show_text(f"换上了{target.name}。", widget.geometry())
    singing = {"active": False}
    sing_bridge = SingBridge()
    singer = Singer(
        make_player(),
        on_line=sing_bridge.line.emit,
        on_finish=sing_bridge.finished.emit,
        on_error=sing_bridge.failed.emit,
        cache_dir=settings.music.directory / ".cache",
    )

    def current_level() -> float:
        speech = core.speaker.level if core.speaker is not None else 0.0
        return max(speech, singer.level)

    widget.set_level_provider(current_level)

    def stop_singing() -> None:
        if not singing["active"]:
            return
        singing["active"] = False
        singer.stop()
        widget.set_emotion("neutral")
        if core.state.state is PetState.SPEAKING:
            core.state.set(PetState.IDLE)

    def stop_all() -> None:
        core.interrupt()
        stop_singing()

    def on_sing_line(text: str) -> None:
        if text.strip():
            bubble.show_text(text, widget.geometry())

    def on_sing_finished() -> None:
        if not singing["active"]:
            return
        singing["active"] = False
        widget.set_emotion("neutral")
        if core.state.state is PetState.SPEAKING:
            core.state.set(PetState.IDLE)

    def on_sing_failed(message: str) -> None:
        stop_singing()
        bubble.show_text(f"唱不了：{message}", widget.geometry())

    sing_bridge.line.connect(on_sing_line, Qt.ConnectionType.QueuedConnection)
    sing_bridge.finished.connect(on_sing_finished, Qt.ConnectionType.QueuedConnection)
    sing_bridge.failed.connect(on_sing_failed, Qt.ConnectionType.QueuedConnection)

    def start_singing(song) -> None:
        stop_all()
        singing["active"] = True
        core.state.set(PetState.SPEAKING)
        widget.set_emotion("happy")
        bubble.show_text(f"♪ {song.display()}", widget.geometry())
        if not singer.sing(song):
            stop_singing()

    def open_song_picker() -> None:
        songs = discover(settings.music.directory)
        if not songs:
            QMessageBox.information(
                widget,
                "唱歌",
                f"没有找到歌曲。\n把 wav / mp3 / flac 放进：\n{settings.music.directory}\n可选同名 .lrc 歌词。",
            )
            return
        dialog = SongPicker(songs)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected is not None:
            start_singing(dialog.selected)

    def open_settings() -> None:
        dialog = SettingsDialog(settings, history=history)
        dialog.history_requested.connect(open_history_window)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.result_values
        widget.set_always_on_top(bool(values.get("always_on_top", True)))
        bubble.set_duration(int(values.get("bubble_ms", settings.ui.bubble_ms)))
        if "scale" in values:
            widget.set_scale(float(values["scale"]))
        runtime["idle_actions"] = bool(values.get("idle_actions", True))
        if "outfit" in values:
            switch_outfit(str(values["outfit"]))
        if "proactive" in values:
            proactive.configure(ProactiveSettings(**values["proactive"]))
        new_key = values.get("api_key")
        if new_key:
            try:
                set_user_env(settings.llm.api_key_env, str(new_key))
                if isinstance(core.backend, MockBackend):
                    core.backend = DeepSeekBackend(settings.llm)
                elif hasattr(core.backend, "set_api_key"):
                    core.backend.set_api_key(str(new_key))
                bubble.show_text("API Key 已保存，立即生效。", widget.geometry())
            except Exception as exc:
                QMessageBox.warning(widget, "API Key", f"保存失败：{exc}")
        else:
            bubble.show_text("设置已保存，重启后全部生效。", widget.geometry())

    def open_memory_viewer() -> None:
        window = viewer.get("window")
        if window is None:
            window = MemoryViewer(core)
            window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            window.destroyed.connect(lambda: viewer.__setitem__("window", None))
            viewer["window"] = window
        window.show()
        window.raise_()
        window.activateWindow()

    running: dict[str, object] = {"turn": None, "memory": None, "hint": None}
    memory_state = {"turns": 0, "last_attempt": 0.0}
    pending = {"text": None}

    def busy_workers() -> bool:
        for key in ("turn", "hint", "memory"):
            worker = running.get(key)
            if worker is not None and getattr(worker, "isRunning", lambda: False)():
                return True
        return False

    def start_pending() -> None:
        if busy_workers():
            return
        text = pending.get("text")
        pending["text"] = None
        if text:
            start_turn(text)

    def report_error(message: str) -> None:
        bubble.show_text(f"出错了：{message}", widget.geometry())
        history.add_system(f"出错了：{message}")

    def start_turn(text: str) -> None:
        worker = TurnWorker(core, text)
        worker.failed.connect(report_error, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(on_turn_finished, Qt.ConnectionType.QueuedConnection)
        running["turn"] = worker
        worker.start()

    def on_turn_finished() -> None:
        running["turn"] = None
        start_pending()
        memory_state["turns"] += 1
        every = max(1, settings.memory.consolidate_every_turns)
        if memory_state["turns"] >= every:
            start_memory(announce=False, force=False, min_new=every)
        QTimer.singleShot(1200, maybe_memory)

    def submit(text: str) -> None:
        clean = text.strip()
        if not clean:
            return
        history.add_user(clean)
        if busy_workers() or core.busy:
            pending["text"] = clean
            stop_all()
            return
        start_turn(clean)

    def on_memory_finished() -> None:
        running["memory"] = None
        start_pending()
        QTimer.singleShot(1200, maybe_memory)

    def start_memory(announce: bool, *, force: bool, min_new: int = 1) -> None:
        current = running.get("memory")
        if current is not None and getattr(current, "isRunning", lambda: False)():
            return
        if busy_workers() or core.busy:
            return
        worker = MemoryWorker(core, force=force, min_new=min_new)

        def memory_done(result) -> None:
            memory_state["turns"] = 0
            if announce and result is not None:
                bubble.show_text(
                    f"整理好了：新增 {result.added} 条记忆，未完事项 {result.loops_added} 条。",
                    widget.geometry(),
                )

        def memory_failed(message: str) -> None:
            if "没有待整理" in message:
                memory_state["turns"] = 0
                return
            if announce:
                bubble.show_text(f"整理失败：{message}", widget.geometry())
                history.add_system(f"整理失败：{message}")

        worker.done.connect(memory_done, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(memory_failed, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(on_memory_finished, Qt.ConnectionType.QueuedConnection)
        running["memory"] = worker
        worker.start()

    def memory_now() -> None:
        start_memory(announce=True, force=True)

    def maybe_memory() -> None:
        if busy_workers() or core.busy:
            return
        now = time.monotonic()
        if now - memory_state["last_attempt"] < 60:
            return
        idle = seconds_since_input()
        minutes = max(1, settings.memory.consolidate_idle_minutes)
        if idle is None or idle < minutes * 60:
            return
        memory_state["last_attempt"] = now
        start_memory(announce=False, force=False, min_new=1)

    def start_hint(hint: str) -> None:
        if core.busy:
            return
        current = running.get("hint")
        if current is not None and getattr(current, "isRunning", lambda: False)():
            return
        worker = HintWorker(core, hint)
        worker.failed.connect(report_error, Qt.ConnectionType.QueuedConnection)

        def hint_done() -> None:
            running["hint"] = None
            start_pending()
            QTimer.singleShot(1200, maybe_memory)

        worker.finished.connect(hint_done, Qt.ConnectionType.QueuedConnection)
        running["hint"] = worker
        worker.start()

    last_tap = {"at": 0.0}

    def react(hint: str, motion: str, sfx_tag: str = "") -> None:
        now = time.monotonic()
        if now - last_tap["at"] < 2.5:
            return
        last_tap["at"] = now
        if sfx_tag and core.sfx_player is not None:
            core.sfx_player.play(sfx_tag)
        widget.play_motion(motion)
        start_hint(hint)

    def persist_position() -> None:
        save_position(state_root, widget.x(), widget.y())

    def persist_scale(scale: float) -> None:
        try:
            write(config_path(), {("ui", "scale"): round(float(scale), 2)})
        except OSError:
            pass
        persist_position()

    widget.on_scale_changed = persist_scale

    proactive = ProactiveScheduler(state_root / "proactive.json", settings.proactive)

    def check_proactive() -> None:
        if busy_workers() or core.busy:
            return
        current = running.get("hint")
        if current is not None and getattr(current, "isRunning", lambda: False)():
            return
        prompt = proactive.due(core.last_activity, core.busy)
        if prompt is None:
            return
        proactive.mark(prompt)
        start_hint(prompt.text)

    def spawn_memory_worker() -> None:
        if not settings.memory.consolidate_on_exit:
            return
        try:
            root = Path(__file__).resolve().parents[2]
            command = [
                sys.executable,
                "-m",
                "murasame",
                "--config",
                str(config_path()),
                "--memory-worker",
            ]
            if isinstance(core.backend, MockBackend):
                command.append("--mock")
            subprocess.Popen(
                command,
                cwd=str(root),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                close_fds=True,
            )
        except Exception:
            pass

    def quit_app() -> None:
        try:
            if voice["recording"]:
                try:
                    recorder.stop(settings.memory.data_dir / "tmp" / "voice_cancel.wav")
                except Exception:
                    pass
            persist_position()
            singer.close()
            core.shutdown()
            spawn_memory_worker()
        finally:
            app.quit()

    recorder = Recorder()
    voice = {"recording": False, "worker": None}

    def show_input() -> None:
        input_box.open_near(widget.geometry())

    def open_history_window() -> None:
        history.show_near(widget.geometry())

    def on_voice_done(text: str) -> None:
        show_input()
        input_box.set_input(text)
        input_box.set_placeholder("识别完成，回车发送")

    def on_voice_failed(message: str) -> None:
        show_input()
        input_box.set_placeholder(f"识别失败：{message}")

    def toggle_voice() -> None:
        if not settings.asr.enabled or not Recorder.available():
            show_input()
            input_box.set_placeholder("语音输入不可用：需要 sounddevice，并在 config 里开启 [asr]")
            return
        if not voice["recording"]:
            try:
                recorder.start()
            except Exception as exc:
                show_input()
                input_box.set_placeholder(f"录音失败：{exc}")
                return
            voice["recording"] = True
            input_box.set_mic_recording(True)
            input_box.set_placeholder("录音中……再点一次结束")
            return

        voice["recording"] = False
        input_box.set_mic_recording(False)
        try:
            wav = recorder.stop(settings.memory.data_dir / "tmp" / "voice.wav")
        except Exception as exc:
            input_box.set_placeholder(f"录音失败：{exc}")
            return
        input_box.set_placeholder("识别中……")
        worker = AsrWorker(wav, settings.asr, input_box.asr_language())
        worker.done.connect(on_voice_done, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(on_voice_failed, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(lambda: voice.__setitem__("worker", None))
        voice["worker"] = worker
        worker.start()

    input_box.mic_clicked.connect(toggle_voice)
    input_box.submitted.connect(submit)
    widget.on_input = show_input
    widget.on_quit = quit_app

    def on_tap(area: str) -> None:
        if core.busy or busy_workers():
            stop_all()
            return
        react(TAP_HINT[area], TAP_MOTION[area])

    def on_head_pat() -> None:
        if core.busy or busy_workers():
            stop_all()
            return
        react(HEAD_PAT_HINT, "Taphair", "pat")

    widget.on_tap = on_tap
    widget.on_head_pat = on_head_pat
    widget.on_moved = persist_position
    widget.on_memory = open_memory_viewer
    widget.on_settings = open_settings
    widget.on_sing = open_song_picker

    stop_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), widget)
    stop_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
    stop_shortcut.activated.connect(stop_all)

    settings_shortcut = QShortcut(QKeySequence("Ctrl+,"), widget)
    settings_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
    settings_shortcut.activated.connect(open_settings)

    def on_state(previous: str, current: str) -> None:
        widget.set_state(current)
        if current == "idle":
            QTimer.singleShot(2200, reset_face_if_idle)

    renderer.state_changed.connect(on_state, Qt.ConnectionType.QueuedConnection)
    renderer.emotion_changed.connect(
        lambda emotion, sound: widget.set_emotion(emotion, sound),
        Qt.ConnectionType.QueuedConnection,
    )

    def reset_face_if_idle() -> None:
        if core.busy or busy_workers():
            return
        widget.set_emotion("neutral")

    def on_sentence(emotion: str, ja: str, zh: str) -> None:
        widget.set_emotion(emotion)
        bubble.show_text(zh or "（字幕缺失）", widget.geometry())
        history.add_assistant(zh)

    renderer.sentence_ready.connect(on_sentence, Qt.ConnectionType.QueuedConnection)

    tray = QSystemTrayIcon(_icon(), app)
    tray.setToolTip("丛雨")
    menu = QMenu()
    menu.setStyleSheet(MENU_STYLE)
    menu.addAction("说话…").triggered.connect(show_input)
    menu.addAction("对话记录").triggered.connect(lambda: history.hide() if history.isVisible() else open_history_window())
    menu.addAction("设置…").triggered.connect(open_settings)
    menu.addAction("记事本…").triggered.connect(open_memory_viewer)
    menu.addAction("显示 / 隐藏").triggered.connect(lambda: widget.hide() if widget.isVisible() else widget.show())
    menu.addAction("立即整理记忆").triggered.connect(memory_now)
    menu.addAction("唱歌…").triggered.connect(open_song_picker)
    menu.addAction("把桌宠移到左上角").triggered.connect(lambda: (widget.move(40, 40), widget.show(), widget.raise_(), persist_position()))
    outfit_menu = menu.addMenu("换装")
    for item in all_outfits():
        action = outfit_menu.addAction(item.name)
        action.triggered.connect(lambda checked=False, outfit_id=item.id: switch_outfit(outfit_id))
    menu.addAction("停止说话").triggered.connect(stop_all)

    loop_menu = menu.addMenu("未完事项")

    def complete_loop(loop_id: str) -> None:
        if core.complete_loop(loop_id):
            bubble.show_text("好，这件事本座记下了。", widget.geometry())
        refresh_loop_menu()

    def refresh_loop_menu() -> None:
        loop_menu.clear()
        loops = [loop for loop in core.loops() if loop.status in ("open", "asked")]
        if not loops:
            empty = loop_menu.addAction("（没有待办）")
            empty.setEnabled(False)
            return
        for loop in loops:
            label = loop.text if len(loop.text) <= 24 else loop.text[:23] + "…"
            if loop.due:
                label += f"（{loop.due}）"
            action = loop_menu.addAction(label)
            action.triggered.connect(lambda checked=False, loop_id=loop.id: complete_loop(loop_id))

    loop_menu.aboutToShow.connect(refresh_loop_menu)
    refresh_loop_menu()

    menu.addSeparator()
    menu.addAction("退出").triggered.connect(quit_app)
    tray.setContextMenu(menu)
    tray.show()

    timer = QTimer()
    timer.setInterval(60_000)
    timer.timeout.connect(check_proactive)
    timer.timeout.connect(maybe_memory)
    timer.start()
    QTimer.singleShot(2500, check_proactive)
    QTimer.singleShot(5000, lambda: start_memory(announce=False, force=True) if settings.memory.consolidate_on_start else None)

    idle_state = {"token": 0}
    idle_timer = QTimer()
    idle_timer.setInterval(45_000)

    def idle_moment() -> None:
        if not runtime["idle_actions"]:
            return
        if core.busy or busy_workers() or not widget.isVisible():
            return
        if random.random() > 0.35:
            return
        emotion = random.choice(["happy", "puzzled", "kittenish", "bashful"])
        idle_state["token"] += 1
        token = idle_state["token"]
        widget.set_emotion(emotion)

        def reset() -> None:
            if idle_state["token"] == token and not core.busy and not busy_workers():
                widget.set_emotion("neutral")

        QTimer.singleShot(4500, reset)

    idle_timer.timeout.connect(idle_moment)
    idle_timer.start()

    widget.show()

    if show_history:
        QTimer.singleShot(800, open_history_window)

    def ensure_visible() -> None:
        widget.show()
        widget.raise_()
        widget.update()

    QTimer.singleShot(1200, ensure_visible)

    if initial_text:
        QTimer.singleShot(800, lambda: submit(initial_text))

    if show_settings:
        QTimer.singleShot(1400, open_settings)

    if sing:
        def sing_now() -> None:
            if sing == "random":
                songs = discover(settings.music.directory)
                if not songs:
                    bubble.show_text("没有找到歌曲。", widget.geometry())
                    return
                song = random.choice(songs)
            else:
                path = Path(sing)
                if not path.exists():
                    bubble.show_text(f"找不到歌曲：{path}", widget.geometry())
                    return
                song = Song(path=path, title=path.stem)
            start_singing(song)

        QTimer.singleShot(1200, sing_now)

    return app.exec()
