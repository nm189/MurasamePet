#!/usr/bin/env python3
"""生成统一的自制表情，并安装到三套服装的 model3.json。

表情参数参考原作立绘：闭眼笑、大笑、难过、哭脸、生气（无阴影）、
惊讶（睁大眼）、可怜、困扰、无奈、温柔。

用法：
    python tools/make_custom_expressions.py
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "assets" / "murasame"
OUTFIT_DIR = ROOT / "assets" / "outfits"

EXPRESSIONS = {
    "sad": [
        ("ParamBrowLY", -1), ("ParamBrowRY", -1),
        ("ParamBrowLAngle", 1), ("ParamBrowRAngle", 1),
        ("ParamBrowLForm", -0.5), ("ParamBrowRForm", -0.5),
        ("ParamEyeLOpen", -0.4), ("ParamEyeROpen", -0.4),
        ("ParamEyeLSmile", -1), ("ParamEyeRSmile", -1),
        ("ParamMouthForm", -1), ("ParamMouthOpenY", 0.1),
    ],
    "sad_cry": [
        ("ParamBrowLY", -1), ("ParamBrowRY", -1),
        ("ParamBrowLAngle", 1), ("ParamBrowRAngle", 1),
        ("ParamBrowLForm", -0.5), ("ParamBrowRForm", -0.5),
        ("ParamEyeLOpen", -0.8), ("ParamEyeROpen", -0.8),
        ("ParamEyeLSmile", -1), ("ParamEyeRSmile", -1),
        ("ParamMouthForm", -1), ("ParamMouthOpenY", 0.55),
        ("ParamCheek", 0.3),
    ],
    "pitiful": [
        ("ParamBrowLY", -0.8), ("ParamBrowRY", -0.8),
        ("ParamBrowLAngle", 1), ("ParamBrowRAngle", 1),
        ("ParamBrowLForm", -0.4), ("ParamBrowRForm", -0.4),
        ("ParamEyeLOpen", -1), ("ParamEyeROpen", -1),
        ("ParamEyeLSmile", -1), ("ParamEyeRSmile", -1),
        ("ParamMouthForm", -0.7), ("ParamMouthOpenY", 0.1),
    ],
    "troubled": [
        ("ParamBrowLY", -0.7), ("ParamBrowRY", -0.7),
        ("ParamBrowLAngle", 1), ("ParamBrowRAngle", 1),
        ("ParamBrowLForm", -0.3), ("ParamBrowRForm", -0.3),
        ("ParamEyeLOpen", -1), ("ParamEyeROpen", -1),
        ("ParamEyeLSmile", -1), ("ParamEyeRSmile", -1),
        ("ParamMouthForm", -1), ("ParamMouthOpenY", 0),
    ],
    "puzzled": [
        ("ParamBrowLY", 0.8), ("ParamBrowRY", -0.6),
        ("ParamBrowLAngle", -0.4), ("ParamBrowRAngle", 0.4),
        ("ParamBrowLForm", 0.4), ("ParamBrowRForm", -0.4),
        ("ParamEyeLSmile", -0.7), ("ParamEyeRSmile", -0.7),
        ("ParamMouthForm", 0.1), ("ParamMouthOpenY", 0.2),
    ],
    "yielding": [
        ("ParamBrowLY", -0.4), ("ParamBrowRY", -0.4),
        ("ParamBrowLAngle", 0.4), ("ParamBrowRAngle", 0.4),
        ("ParamBrowLForm", -0.3), ("ParamBrowRForm", -0.3),
        ("ParamEyeLOpen", -0.35), ("ParamEyeROpen", -0.35),
        ("ParamEyeLSmile", -0.5), ("ParamEyeRSmile", -0.5),
        ("ParamMouthForm", 0.4),
    ],
    "resigned": [
        ("ParamBrowLY", -0.6), ("ParamBrowRY", -0.6),
        ("ParamBrowLAngle", 0.6), ("ParamBrowRAngle", 0.6),
        ("ParamBrowLForm", -0.2), ("ParamBrowRForm", -0.2),
        ("ParamEyeLOpen", -1), ("ParamEyeROpen", -1),
        ("ParamEyeLSmile", -0.5), ("ParamEyeRSmile", -0.5),
        ("ParamMouthForm", -0.2),
    ],
    "laugh": [
        ("ParamEyeLOpen", -1), ("ParamEyeROpen", -1),
        ("ParamEyeLSmile", -1), ("ParamEyeRSmile", -1),
        ("ParamBrowLY", 0.6), ("ParamBrowRY", 0.6),
        ("ParamBrowLAngle", -0.6), ("ParamBrowRAngle", -0.6),
        ("ParamMouthForm", 1), ("ParamMouthOpenY", 0.6),
        ("ParamCheek", 0.4),
    ],
    "angry_soft": [
        ("ParamBrowLY", -1), ("ParamBrowRY", -1),
        ("ParamBrowLAngle", 1), ("ParamBrowRAngle", 1),
        ("ParamBrowLForm", 0.6), ("ParamBrowRForm", 0.6),
        ("ParamEyeLOpen", -0.1), ("ParamEyeROpen", -0.1),
        ("ParamMouthForm", -0.6), ("ParamMouthOpenY", 0.25),
    ],
    "surprised_wide": [
        ("ParamBrowLY", 1), ("ParamBrowRY", 1),
        ("ParamBrowLAngle", -1), ("ParamBrowRAngle", -1),
        ("ParamBrowLForm", 0.5), ("ParamBrowRForm", 0.5),
        ("ParamMouthForm", 0), ("ParamMouthOpenY", 0.75),
    ],
    "warm": [
        ("ParamBrowLY", 0.3), ("ParamBrowRY", 0.3),
        ("ParamBrowLAngle", -0.4), ("ParamBrowRAngle", -0.4),
        ("ParamMouthForm", 0.6),
    ],
}


def write_expressions(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, params in EXPRESSIONS.items():
        payload = {
            "Type": "Live2D Expression",
            "Parameters": [{"Id": key, "Value": value, "Blend": "Add"} for key, value in params],
        }
        (directory / f"{name}.exp3.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
        )


BASE_EXPRESSIONS = [f"exp{index}.exp3" for index in range(1, 8)]


def install_base_expressions(directory: Path, source: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name in BASE_EXPRESSIONS:
        source_file = source / f"{name}.json"
        if source_file.exists():
            shutil.copy2(source_file, directory / source_file.name)


def register(model3: Path) -> None:
    if not model3.exists():
        return
    backup = model3.with_suffix(".json.bak")
    if not backup.exists():
        shutil.copy2(model3, backup)
    data = json.loads(model3.read_text(encoding="utf-8"))
    refs = data.setdefault("FileReferences", {}).setdefault("Expressions", [])
    names = {item.get("Name") for item in refs}
    for name in [*BASE_EXPRESSIONS, *EXPRESSIONS]:
        if name not in names:
            refs.append({"Name": name, "File": f"exp/{name}.json"})
    model3.write_text(json.dumps(data, ensure_ascii=False, indent="\t"), encoding="utf-8")


def main() -> int:
    if not MODEL_DIR.exists():
        print(f"找不到模型目录：{MODEL_DIR}")
        return 1

    write_expressions(MODEL_DIR / "exp")
    register(MODEL_DIR / "Murasame.model3.json")

    targets = [
        OUTFIT_DIR / "school",
        OUTFIT_DIR / "kimono",
        OUTFIT_DIR / "yukata",
    ]
    for target in targets:
        if not target.exists():
            continue
        install_base_expressions(target / "exp", MODEL_DIR / "exp")
        write_expressions(target / "exp")
        model3 = next(target.glob("*.model3.json"), None)
        if model3 is not None:
            register(model3)

    print(f"已生成 {len(EXPRESSIONS)} 个表情：{', '.join(EXPRESSIONS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
