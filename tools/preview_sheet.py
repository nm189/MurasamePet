#!/usr/bin/env python3
"""导出所有表情的对照表（关掉眨眼/待机动作，避免抓拍错表情）。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import live2d
from PIL import Image, ImageDraw
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from murasame.config import load_settings
from murasame.gui.live2d_widget import PetWidget
from murasame.gui.presets import ALL_EXPRESSIONS


def build_sheet(images: list[tuple[str, Path]], out: Path) -> None:
    cell_w, cell_h = 300, 330
    cols = 4
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (cell_w * cols, cell_h * rows), (24, 24, 32))
    draw = ImageDraw.Draw(sheet)
    for index, (label, path) in enumerate(images):
        image = Image.open(path).convert("RGB")
        width, height = image.size
        face = image.crop((int(width * 0.18), int(height * 0.02), int(width * 0.82), int(height * 0.32)))
        face.thumbnail((cell_w - 20, cell_h - 50))
        x = (index % cols) * cell_w + (cell_w - face.width) // 2
        y = (index // cols) * cell_h + 10
        sheet.paste(face, (x, y))
        draw.text(((index % cols) * cell_w + 10, (index // cols) * cell_h + cell_h - 28), label, fill=(230, 230, 240))
    sheet.save(out)


def main() -> int:
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "D:/_research/sheet")
    out_dir.mkdir(parents=True, exist_ok=True)

    live2d.init()
    app = QApplication([sys.argv[0]])
    settings = load_settings()
    widget = PetWidget(settings.ui.model, 380, 760, always_on_top=False)
    widget.set_idle_enabled(False)
    widget.show()

    steps: list[tuple[str, str | None]] = [("neutral", None)]
    steps += [(name, name) for name in ALL_EXPRESSIONS]
    saved: list[tuple[str, Path]] = []
    index = {"value": 0}

    def tick() -> None:
        if index["value"] >= len(steps):
            widget.close()
            build_sheet(saved, out_dir / "sheet.png")
            print(f"saved {out_dir / 'sheet.png'}")
            app.quit()
            return

        label, expression = steps[index["value"]]
        model = widget._model
        if model is not None:
            model.StopAllMotions()
            model.SetAutoBlink(False)
            model.SetAutoBreath(False)
            if expression is None:
                model.ResetExpression()
            else:
                model.SetExpression(expression)
            widget.update()
            app.processEvents()

        def capture() -> None:
            if model is not None:
                image = widget.grabFramebuffer()
                path = out_dir / f"{label}.png"
                image.save(str(path), "PNG")
                saved.append((label, path))
            index["value"] += 1
            QTimer.singleShot(100, tick)

        # 表情有淡入时间，等它站稳再抓
        QTimer.singleShot(650, capture)

    QTimer.singleShot(1500, tick)
    app.exec()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
