#!/usr/bin/env python3
"""情绪 → 表情 对照预览。

用法（项目根目录）：
    python tests/test_emo.py --outfit school
    python tests/test_emo.py --outfit kimono --out tests/test_emo

会弹出 Live2D 窗口，逐个表情截图，最后合成 tests/test_emo/<outfit>_sheet.png。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from murasame.protocol import EMOTIONS


def build_sheet(rows, out: Path) -> None:
    from PIL import Image, ImageDraw

    cell_w, cell_h = 300, 350
    cols = 4
    rows_count = (len(rows) + cols - 1) // cols
    sheet = Image.new("RGB", (cell_w * cols, cell_h * rows_count), (24, 24, 32))
    draw = ImageDraw.Draw(sheet)
    for index, (emotion, expression, path) in enumerate(rows):
        image = Image.open(path).convert("RGB")
        width, height = image.size
        face = image.crop((int(width * 0.18), int(height * 0.02), int(width * 0.82), int(height * 0.32)))
        face.thumbnail((cell_w - 20, cell_h - 60))
        x = (index % cols) * cell_w + (cell_w - face.width) // 2
        y = (index // cols) * cell_h + 8
        sheet.paste(face, (x, y))
        draw.text(((index % cols) * cell_w + 8, (index // cols) * cell_h + cell_h - 34), emotion, fill=(240, 240, 250))
        draw.text(((index % cols) * cell_w + 8, (index // cols) * cell_h + cell_h - 18), expression, fill=(150, 150, 200))
    sheet.save(out)


def render(outfit_id: str, out_dir: Path) -> None:
    import live2d
    from PyQt6.QtCore import QTimer
    from PyQt6.QtGui import QSurfaceFormat
    from PyQt6.QtWidgets import QApplication

    from murasame.gui.live2d_widget import PetWidget
    from murasame.gui.outfits import get_outfit

    outfit = get_outfit(outfit_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    live2d.init()
    surface = QSurfaceFormat()
    surface.setAlphaBufferSize(8)
    QSurfaceFormat.setDefaultFormat(surface)
    app = QApplication([sys.argv[0]])
    widget = PetWidget(
        outfit.model,
        380,
        760,
        always_on_top=False,
        expressions=outfit.expressions,
        motions=outfit.motions,
        blink=outfit.blink,
    )
    widget.set_idle_enabled(False)
    widget.show()

    steps = list(EMOTIONS)
    index = {"value": 0}
    rows: list[tuple[str, str, Path]] = []

    def tick() -> None:
        if index["value"] >= len(steps):
            widget.close()
            build_sheet(rows, out_dir / f"{outfit.id}_sheet.png")
            print(f"\n保存：{out_dir / f'{outfit.id}_sheet.png'}")
            app.quit()
            return

        emotion = steps[index["value"]]
        options = outfit.expressions.get(emotion) or [None]
        expression = options[0]
        model = widget._model
        if model is not None:
            model.StopAllMotions()
            model.SetAutoBlink(False)
            model.SetAutoBreath(False)
            if expression:
                model.SetExpression(expression)
            else:
                model.ResetExpression()
            widget.update()
            app.processEvents()

        def capture() -> None:
            image = widget.grabFramebuffer()
            path = out_dir / f"{outfit.id}_{emotion}.png"
            image.save(str(path), "PNG")
            rows.append((emotion, expression or "neutral", path))
            print(f"{emotion:11s} -> {expression or 'neutral'}")
            index["value"] += 1
            QTimer.singleShot(80, tick)

        QTimer.singleShot(650, capture)

    QTimer.singleShot(1500, tick)
    app.exec()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="情绪-表情对照预览")
    parser.add_argument("--outfit", default="school", choices=["school", "kimono", "yukata"])
    parser.add_argument("--out", default=str(Path(__file__).parent / "test_emo"))
    args = parser.parse_args(argv)
    render(args.outfit, Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
