#!/usr/bin/env python3
"""逐个渲染表情并存图，用于人工标定 exp1~exp7。

用法（用 .venv 里的 python）：
    python tools/preview_expressions.py --out D:/_research/exprs

会短暂弹出一个透明窗口，逐个切换表情并抓取 OpenGL 画面，结束后自动退出。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import live2d
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from murasame.config import load_settings
from murasame.gui.live2d_widget import PetWidget
from murasame.gui.presets import ALL_EXPRESSIONS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="导出全部表情截图")
    parser.add_argument("--out", default="exprs", help="输出目录")
    parser.add_argument("--width", type=int, default=380)
    parser.add_argument("--height", type=int, default=760)
    args = parser.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    live2d.init()
    app = QApplication([sys.argv[0]])
    settings = load_settings()
    widget = PetWidget(settings.ui.model, args.width, args.height, always_on_top=False)
    widget.show()

    steps: list[tuple[str, object]] = [("neutral", lambda: widget._model and widget._model.ResetExpression())]
    steps += [(name, lambda name=name: widget._model and widget._model.SetExpression(name)) for name in ALL_EXPRESSIONS]
    steps.append(("sleeping", lambda: widget.set_sleeping(True)))

    index = {"value": 0}

    def capture(label: str) -> None:
        image = widget.grabFramebuffer()
        image.save(str(out / f"{label}.png"), "PNG")
        print(f"saved {label}.png")

    def tick() -> None:
        if index["value"] >= len(steps):
            widget.close()
            app.quit()
            return
        label, action = steps[index["value"]]
        action()
        QTimer.singleShot(300, lambda label=label: capture(label))
        index["value"] += 1

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(700)
    QTimer.singleShot(200, tick)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
