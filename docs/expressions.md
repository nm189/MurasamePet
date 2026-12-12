# 表情与换装

## 三套服装

模型都收在 `assets/outfits/`：

| id | 名称 | 目录 | 动作 | 眨眼 | 表情 |
|---|---|---|---|---|---|
| school | 校服 | `school/` | ✅ 待机/摸头 | ✅ | exp1–7 + 自制 |
| kimono | 和服 | `kimono/` | ❌ | ✅ | 目前无，待补 |
| yukata | 浴衣 | `yukata/` | ❌ | ❌（手动） | 8 个原版表情 |

换装入口：右键/托盘 →「换装」，或设置 → 界面 → 服装。运行中直接换模型，不用重启。

## 与原作立绘的对应

参考图在 `D:\素材\丛雨原立绘参考\school`（23 张）。当前映射：

| 情绪 | 表情变体 | 对应原作 |
|---|---|---|
| neutral | 默认 | neutral |
| happy | exp2 / exp1 / laugh | smiling2 / smiling1 / happy |
| sad | sad / pitiful / troubled | sad / pitiful / troubled |
| angry | angry_soft | angry（去掉了阴影） |
| surprised | surprised_wide | surprised / astonished |
| bashful | exp7 | bashful |
| flustered | exp6 | flustered |
| puzzled | puzzled | puzzled / inquiring |
| kittenish | exp7 | smiling / bashful |
| yielding | yielding / resigned | resigned / chagrined |

原作的 `disgusted / panicked / repelled` 是带阴影的夸张表情，暂时不做进日常对话；
需要的话可以单独加到映射里。

## 自制表情

原模型没有难过/笑/哭等参数组合，已用参数拼出：

- `sad`：垂眉 + 嘴角向下
- `sad_cry`：垂眉 + 闭眼 + 张嘴（没有泪参数）
- `puzzled`：一高一低眉毛
- `yielding`：半闭眼 + 浅笑
- `laugh`：闭眼 + 张嘴 + 脸红

生成器：`python tools/make_custom_expressions.py`（写入三套服装的 `exp/` 并注册到各自 model3）。

三套服装现在共用同一套表情参数（和服/浴衣的 moc3 都带标准眉毛/眼睛/嘴参数），
所以原作立绘的表情设计可以通用；差别只在动作和眨眼能力。

## 用 Cubism Editor 5 补表情

> 只有**和服**（`assets/outfits/kimono/Murasame.cmo3`）带可编辑的 Cubism 源文件；
> 校服和浴衣只有 moc3，无法在 Cubism 里改网格/新增部件。
> 但三套模型的标准表情参数是同一套，所以可以在和服 cmo3 里调好表情、
> 导出 `.exp3.json`，再注册到校服/浴衣的 model3（`tools/make_custom_expressions.py`
> 已经会自动把表情装到三套服装）。

1. 打开对应 `.cmo3`（和服的在 `assets/outfits/kimono/Murasame.cmo3`）；
2. 新建 Expression，调参数后导出 `.exp3.json` 到模型的 `exp/` 目录；
3. 在 `model3.json` 的 `FileReferences.Expressions` 里加一条：
   ```json
   {"Name": "sad", "File": "exp/sad.exp3.json"}
   ```
4. 在 `murasame/gui/outfits.py` 对应服装的 `expressions` 里填上新名字。

常用参数（Live2D 标准）：

| 参数 | 范围 | 用途 |
|---|---|---|
| `ParamBrowLY/RY` | -1~1 | 眉毛上下 |
| `ParamBrowLAngle/RAngle` | -1~1 | 眉毛角度（难过/生气） |
| `ParamEyeLOpen/ROpen` | 0~1 | 眼睛开合（0 闭眼） |
| `ParamEyeLSmile/RSmile` | 0~1 | 笑眼形状 |
| `ParamMouthForm` | -1~1 | 嘴角（负=向下） |
| `ParamMouthOpenY` | 0~1 | 张嘴 |
| `ParamCheek` | 0~1 | 脸红 |

注意：这套模型**没有泪水参数/贴图**，做不出真正的泪痕；需要的话得在 Cubism 里加泪滴部件，或用透明泪痕图层。

## 查看每个情绪的表情

```powershell
python tests/test_emo.py --outfit school
python tests/test_emo.py --outfit kimono
python tests/test_emo.py --outfit yukata
```

输出在 `tests/test_emo/<outfit>_sheet.png`，每格标注「情绪 → 表情名」。
