#!/usr/bin/env python3
"""生成转写校对页面 refs/review.html。

打开后可以逐条播放参考音、直接修改文本，改完点"导出 transcripts.tsv"，
用它覆盖 refs/transcripts.tsv，再运行 tools/build_manifest.py。

用法：
    python tools/review_transcripts.py
"""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

# 之前人工看出来的可疑转写，标出来提醒重点核对
SUSPICIOUS = (
    "阪神",
    "弾を取",
    "巫女姫の婚約者",
    "に過ぎ。",
    "だから…これで",
    "叢雨、叢雨、叢雨",
)

STYLE = """
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:#15151d;color:#e8e8f0;font:14px/1.5 "Microsoft YaHei UI",system-ui,sans-serif}
header{position:sticky;top:0;z-index:10;background:#1d1d28;border-bottom:1px solid #33334a;padding:12px 18px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
h1{font-size:16px;margin:0 16px 0 0}
button{background:#3a3a58;color:#fff;border:1px solid #55557a;border-radius:8px;padding:7px 14px;cursor:pointer;font-size:13px}
button:hover{background:#4a4a70}
button.primary{background:#2f6f52;border-color:#3f8f6a}
button.primary:hover{background:#3a8a66}
#search{background:#101018;border:1px solid #3a3a55;color:#eee;border-radius:8px;padding:7px 12px;min-width:220px}
.stat{color:#9aa;font-size:12px}
section{padding:8px 18px 24px}
h2{font-size:15px;color:#b9b9e0;margin:22px 0 10px;border-left:3px solid #5a5a90;padding-left:8px}
.card{display:grid;grid-template-columns:280px 1fr;gap:12px;background:#1c1c27;border:1px solid #2e2e44;border-radius:10px;padding:10px 12px;margin-bottom:8px}
.card.flagged{border-color:#7a5a2a;background:#221d16}
.meta{font-size:12px;color:#9a9ab8}
.meta code{color:#cfcfe8}
.badge{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;margin-left:6px}
.badge.warn{background:#5a3d13;color:#f0c37a}
.badge.sfx{background:#2a3d55;color:#9cc4ee}
audio{width:100%;margin-top:6px;height:32px}
textarea{width:100%;background:#101018;color:#f2f2f7;border:1px solid #3a3a55;border-radius:8px;padding:8px 10px;font:14px/1.6 "Microsoft YaHei UI",monospace;resize:vertical;min-height:52px}
textarea:focus{outline:none;border-color:#8a8ac8}
.empty textarea{border-color:#a04040}
.note{color:#8a8aa8;font-size:12px;margin:4px 0 0}
"""

SCRIPT = """
const cards = () => [...document.querySelectorAll('.card[data-file]')];
function refresh(){
  let empty=0, flagged=0;
  for(const card of cards()){
    const ta=card.querySelector('textarea');
    const v=ta.value.trim();
    card.classList.toggle('empty', !v);
    if(!v) empty++;
    if(card.dataset.flag==='1') flagged++;
  }
  document.getElementById('empty').textContent = empty;
  document.getElementById('flagged').textContent = flagged;
}
function exportTsv(){
  let out='file\\temotion\\tduration\\ttext\\n';
  for(const card of cards()){
    const text=card.querySelector('textarea').value.replace(/[\\t\\r\\n]+/g,' ').trim();
    out += [card.dataset.file, card.dataset.emotion, card.dataset.duration, text].join('\\t')+'\\n';
  }
  const blob=new Blob([out],{type:'text/tab-separated-values;charset=utf-8'});
  const url=URL.createObjectURL(blob);
  const a=document.createElement('a');
  a.href=url; a.download='transcripts.tsv'; a.click();
  setTimeout(()=>URL.revokeObjectURL(url), 2000);
}
function filter(){
  const q=document.getElementById('search').value.trim().toLowerCase();
  for(const card of cards()){
    const hay=(card.dataset.file+' '+card.querySelector('textarea').value).toLowerCase();
    card.style.display = !q || hay.includes(q) ? '' : 'none';
  }
}
for(const card of cards()){
  card.querySelector('textarea').addEventListener('input', refresh);
}
document.getElementById('export').addEventListener('click', exportTsv);
document.getElementById('search').addEventListener('input', filter);
refresh();
"""


def load_sfx(root: Path) -> set[str]:
    manifest = root / "sfx" / "manifest.json"
    if not manifest.exists():
        return set()
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()
    names = set()
    for item in payload.get("items", []):
        if isinstance(item, dict) and item.get("file"):
            names.add((manifest.parent / item["file"]).resolve().relative_to(root.resolve()).as_posix())
    return names


def flag_for(relative: str, text: str, sfx: set[str]) -> tuple[str, str]:
    if relative in sfx:
        return "", "音效"
    if not text.strip():
        return "1", "空转写"
    if len(text.strip()) <= 4:
        return "1", "偏短"
    for needle in SUSPICIOUS:
        if needle in text:
            return "1", "疑似误识别"
    return "", ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成转写校对页面")
    parser.add_argument("--root", default="refs")
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)

    root = Path(args.root)
    tsv = root / "transcripts.tsv"
    if not tsv.exists():
        print(f"找不到 {tsv}")
        return 2

    rows = list(csv.reader(tsv.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    header, data = rows[0], rows[1:]
    sfx = load_sfx(root)

    grouped: dict[str, list[list[str]]] = {}
    for row in data:
        if len(row) < 4:
            continue
        grouped.setdefault(row[1], []).append(row)

    order = ["neutral", "happy", "sad", "angry", "surprised",
             "bashful", "flustered", "puzzled", "kittenish", "yielding"]
    emotions = [name for name in order if name in grouped] + sorted(set(grouped) - set(order))

    parts = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<title>参考音转写校对</title>",
        f"<style>{STYLE}</style></head><body>",
        "<header>",
        "<h1>参考音转写校对</h1>",
        "<input id='search' placeholder='搜索文件名或文本…'>",
        "<button id='export' class='primary'>导出 transcripts.tsv</button>",
        f"<span class='stat'>共 {sum(len(v) for v in grouped.values())} 条 · 空文本 <b id='empty'>0</b> · 重点核对 <b id='flagged'>0</b></span>",
        "</header>",
        "<section>",
        "<p class='note'>逐条播放、修改文本；点右上角导出，用下载的文件覆盖 refs/transcripts.tsv，再运行 <code>python tools/build_manifest.py</code>。</p>",
    ]

    for emotion in emotions:
        parts.append(f"<h2>{html.escape(emotion)}（{len(grouped[emotion])}）</h2>")
        for row in sorted(grouped[emotion], key=lambda item: item[0]):
            relative, _emotion, duration, text = row[0], row[1], row[2], row[3]
            flag, label = flag_for(relative, text, sfx)
            cls = "card flagged" if flag == "1" else "card"
            badge = f"<span class='badge warn'>{label}</span>" if label else ""
            if relative in sfx:
                badge = "<span class='badge sfx'>音效 · 不参与 TTS</span>"
            parts.append(
                f"<div class='{cls}' data-file='{html.escape(relative)}' data-emotion='{html.escape(emotion)}'"
                f" data-duration='{html.escape(duration)}' data-flag='{flag}'>"
                "<div>"
                f"<div class='meta'><code>{html.escape(relative)}</code>{badge}</div>"
                f"<div class='meta'>{html.escape(duration)}s</div>"
                f"<audio controls preload='none' src='{html.escape(relative)}'></audio>"
                "</div>"
                f"<textarea spellcheck='false'>{html.escape(text)}</textarea>"
                "</div>"
            )

    parts.append("</section>")
    parts.append(f"<script>{SCRIPT}</script></body></html>")

    out = Path(args.out) if args.out else root / "review.html"
    out.write_text("\n".join(parts), encoding="utf-8")
    print(f"已生成 {out}（{sum(len(v) for v in grouped.values())} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
