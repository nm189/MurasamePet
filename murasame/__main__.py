"""CLI 入口：`python -m murasame`。

现在只跑文字链路（DeepSeek / Mock + 记忆 + 睡觉整理），
Live2D、语音、QQ/OOPZ 都留了接口，后续接入。
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from .app import MurasameApp
from .config import load_settings
from .llm.deepseek import DeepSeekBackend
from .llm.mock import MockBackend
from .memory.consolidate import ConsolidationError, consolidate_pending
from .memory.store import MemoryStore
from .render.base import LogRenderer
from .voice.gpt_sovits import GPTSoVITSClient
from .voice.manifest import RefTable
from .voice.playback import NullPlayer, make_player
from .voice.speaker import Speaker

HELP = """命令：
  /help            显示帮助
  /state           当前状态
  /stats           记忆统计
  /memories        列出长期记忆
  /recall <词>     测试召回
  /loops           列出未完事项
  /done <id>       把未完事项标记为完成
  /forget <词|id>  删除匹配的长期记忆
  /consolidate      立即整理新增对话
  /quit            退出
"""


def build_app(args: argparse.Namespace) -> MurasameApp:
    settings = load_settings(args.config)
    backend = MockBackend() if args.mock else DeepSeekBackend(settings.llm)

    speaker = None
    if args.speak or settings.tts.enabled:
        try:
            refs = RefTable.load(settings.tts.manifest)
            client = GPTSoVITSClient(
                settings.tts.base_url, refs, settings.tts.timeout,
                sample_steps=settings.tts.sample_steps,
                text_split=settings.tts.text_split,
                cache_dir=settings.memory.data_dir / "tts_cache",
                rotate_refs=settings.tts.rotate_refs,
            )
            player = make_player() if settings.tts.play else NullPlayer()
            speaker = Speaker(
                client,
                player,
                on_error=lambda sentence, exc: print(f"[TTS] {exc}", file=sys.stderr),
                mouth_delay_ms=settings.tts.mouth_delay_ms,
            )
            print(f"TTS 已启用：{len(refs)} 条参考音 @ {settings.tts.base_url}")
        except Exception as exc:
            print(f"TTS 未启用：{exc}", file=sys.stderr)

    return MurasameApp(settings, backend, LogRenderer(), speaker=speaker)


def print_sentences(sentences) -> None:
    for sentence in sentences:
        print(f"  [{sentence.emotion}] {sentence.ja}")
        print(f"          {sentence.zh}")


def repl(app: MurasameApp) -> int:
    print(f"丛雨 CLI（{app.settings.llm.model if not isinstance(app.backend, MockBackend) else 'mock'}）")
    print("输入 /help 查看命令。")
    while True:
        try:
            line = input("\n主人> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line in ("/quit", "/exit"):
            return 0
        if line == "/help":
            print(HELP)
            continue
        if line == "/state":
            print(app.state.state.value)
            continue
        if line == "/stats":
            print(app.stats())
            continue
        if line == "/memories":
            records = app.memories()
            if not records:
                print("（还没有长期记忆）")
            for record in records:
                print(f"  {record.id} {record.date} [{record.kind}] {record.text}")
            continue
        if line.startswith("/recall "):
            for record in app.recall(line[8:].strip()):
                print(f"  {record.date} [{record.kind}] {record.text}")
            continue
        if line == "/loops":
            loops = app.loops()
            if not loops:
                print("（没有未完事项）")
            for loop in loops:
                print(f"  {loop.id} {loop.text} due={loop.due} ({loop.status})")
            continue
        if line.startswith("/done "):
            loop_id = line[6:].strip()
            print("已标记完成" if app.complete_loop(loop_id) else "没找到这条未完事项")
            continue
        if line.startswith("/forget "):
            removed = app.forget(line[8:].strip())
            print(f"删除了 {removed} 条记忆")
            continue
        if line.startswith("/consolidate"):
            try:
                result = app.consolidate(force=True)
            except Exception as exc:
                print(f"整理失败：{exc}")
                continue
            print(f"整理完成：{', '.join(result.days)} 新增 {result.added} 条，合并 {result.merged} 条，"
                  f"未完事项 {result.loops_added} 条")
            continue
        if line.startswith("/"):
            print("未知命令，/help 查看")
            continue

        try:
            sentences = app.respond(line)
        except Exception as exc:
            print(f"出错了：{exc}")
            continue
        if not sentences:
            print("（她没有说话）")
        else:
            print_sentences(sentences)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="murasame", description="丛雨桌宠核心框架")
    parser.add_argument("--config", help="配置文件路径（默认项目根目录 config.toml）")
    parser.add_argument("--mock", action="store_true", help="使用离线 Mock 后端，不需要 API Key")
    parser.add_argument("--once", help="只发一句话然后退出")
    parser.add_argument("--consolidate", action="store_true", help="整理新增对话后退出")
    parser.add_argument("--memory-worker", action="store_true", help="后台整理新增对话（不启动 GUI/TTS）")
    parser.add_argument("--stats", action="store_true", help="打印统计后退出")
    parser.add_argument("--speak", action="store_true", help="强制启用 TTS（即使配置里没开）")
    parser.add_argument("--warmup", action="store_true", help="预热所有参考音后退出")
    parser.add_argument("--gui", action="store_true", help="打开 Live2D 桌宠窗口")
    parser.add_argument("--settings", action="store_true", help="打开桌宠并直接弹出设置窗口")
    parser.add_argument("--history", action="store_true", help="打开桌宠并显示对话记录窗口")
    parser.add_argument("--reset-position", action="store_true", help="忽略保存的位置，把桌宠放到左上角")
    parser.add_argument("--say", help="GUI 启动后自动发送这句话（测试用）")
    parser.add_argument("--sing", nargs="?", const="random", help="GUI 启动后唱歌：文件路径或 random（测试用）")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.memory_worker or args.consolidate:
        try:
            settings = load_settings(args.config)
            backend = MockBackend() if args.mock else DeepSeekBackend(settings.llm)
            store = MemoryStore(settings.memory)
            result = consolidate_pending(
                store,
                backend,
                force=True,
                min_new=1,
                max_days=max(1, settings.memory.consolidate_max_days),
            )
        except ConsolidationError as exc:
            print(f"整理跳过：{exc}")
            return 0
        except Exception as exc:
            print(f"整理失败：{exc}", file=sys.stderr)
            return 1
        print(f"整理完成：{', '.join(result.days)} 新增 {result.added} 条，合并 {result.merged} 条")
        return 0

    if args.warmup:
        try:
            settings = load_settings(args.config)
            refs = RefTable.load(settings.tts.manifest)
            client = GPTSoVITSClient(
                settings.tts.base_url, refs, settings.tts.timeout,
                sample_steps=settings.tts.sample_steps,
                text_split=settings.tts.text_split,
            )
            ok, failed = client.warmup()
        except Exception as exc:
            print(f"预热失败：{exc}", file=sys.stderr)
            return 1
        print(f"预热完成：成功 {ok} 条，失败 {failed} 条")
        return 0 if failed == 0 else 1

    if args.gui or args.sing or args.settings or args.history:
        try:
            settings = load_settings(args.config)
            backend = MockBackend() if args.mock else DeepSeekBackend(settings.llm)
        except Exception as exc:
            print(f"启动失败：{exc}", file=sys.stderr)
            return 2
        if args.config:
            os.environ["MURASAME_CONFIG"] = str(args.config)
        from .gui.main import run as run_gui

        return run_gui(
            settings,
            backend,
            args.say,
            sing=args.sing,
            show_settings=args.settings,
            reset_position=args.reset_position,
            show_history=args.history,
        )

    try:
        app = build_app(args)
    except Exception as exc:
        print(f"启动失败：{exc}", file=sys.stderr)
        return 2

    try:
        if args.stats:
            print(app.stats())
            return 0
        if args.consolidate:
            try:
                result = app.consolidate(force=True)
            except Exception as exc:
                print(f"整理失败：{exc}", file=sys.stderr)
                return 1
            print(f"整理完成：{', '.join(result.days)} 新增 {result.added} 条，合并 {result.merged} 条")
            return 0
        if args.once:
            try:
                print_sentences(app.respond(args.once))
            except Exception as exc:
                print(f"出错了：{exc}", file=sys.stderr)
                return 1
            return 0
        return repl(app)
    finally:
        app.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
