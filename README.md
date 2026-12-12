# 丛雨桌宠 · 核心框架

一个**本地优先**的 AI 桌宠：DeepSeek 负责对话，本地负责记忆，角色表现层以后接 Live2D 与 GPT-SoVITS。

当前版本是**框架**，不是成品：

| 能力 | 状态 |
|---|---|
| 逐句输出协议（情绪 + 日文 + 中文字幕） | ✅ 已实现 |
| DeepSeek 流式对话 | ✅ 已实现 |
| 对话记录（jsonl，7 天热存 / 90 天归档） | ✅ 已实现 |
| 长期记忆整理（增量提取，带证据校验） | ✅ 每 N 轮 / 空闲 / 启停后台整理，不占显存 |
| 长期记忆召回（中文二元组 + BM25 + 重要度/新近度） | ✅ 已实现 |
| 未完事项（到期主动追问） | ✅ 数据结构与召回已通 |
| 情绪参考音 | ✅ 10 类 44 条已收录，转写已校对，41 条进清单 |
| 音效（笑/哭/惊叹） | ✅ `refs/sfx/`，由台词第三段标签触发 |
| 语音合成接入 GUI | ✅ `tts.enabled = true` 时逐句合成并驱动口型 |
| Live2D 渲染（PyQt6 + live2d-py） | ✅ 透明窗口、表情、动作、视线、眨眼/呼吸 |
| 桌宠交互 | ✅ 拖拽、双击说话、右键菜单、托盘 |
| 点击互动 | ✅ 头发/脸/胸口/裙摆/腿 + 摸头，触发动作和反应 |
| 打断 | ✅ 点她 / Esc / 托盘"停止说话"，同时取消生成与播放 |
| 自动记忆整理 | ✅ 每 8 轮 / 空闲 3 分钟 / 启动补整理 / 退出后台整理；只调用 DeepSeek，不加载 TTS |
| 未完事项 | ✅ 提醒一次后关闭；托盘可查看并手动标记完成 |
| 记忆查看器 | ✅ 右键/托盘「记事本…」：看/删长期记忆、未完事项、每日摘要 |
| 桌面感知 | ✅ 前台窗口进程/标题进上下文，`[desktop]` 可关 |
| 多显示器 | ✅ 按保存坐标所在屏幕恢复位置 |
| 空闲小动作 | ✅ 空闲时偶尔换个表情，几秒后恢复 |
| 模型大小 | ✅ 设置里 0.4–2.0 缩放，`Ctrl+滚轮` 实时调；透明区域不响应点击/拖动 |
| 表情变体 | ✅ 一个情绪多套表情（开心：微笑/闭眼笑/大笑；伤心：难过/哭脸），按音效选变体 |
| 换装 | ✅ 校服 / 和服 / 浴衣，右键「换装」运行中切换 |
| 情绪表情预览 | ✅ `python tests/test_emo.py --outfit school` 输出对照表 |
| 设置界面 | ✅ 托盘/右键「设置…」：对话、语音、作息、桌面、界面 |
| 字幕/口型 | ✅ 字幕与语音同时开始；口型延迟可调（`mouth_delay_ms`） |
| 唱歌 | ✅ 右键/托盘「唱首歌…」：wav/mp3/flac + LRC 逐行字幕，口型跟随 |
| 对话记录 | ✅ 设置里「对话记录」页签可直接看；也可独立窗口打开，默认不随启动弹出 |
| 语音输入 | ✅ 输入框 🎤：录音 → 本地 faster-whisper → 文字进输入框；旁边可切「日 / 中」 |
| 时间 / 节日 | ✅ 时段、公历节日、农历节日（需 lunardate）、樱花季/盂兰盆 |
| 主动说话 | ✅ 节日 > 时段问候 > 空闲搭话；意向度 1–5 决定随机空闲/冷却区间（5 很黏：空闲 30 秒–2 分钟，间隔 30 秒–3 分钟） |
| 窗口位置记忆 | ✅ `data/ui_state.json` |
| Live2D 渲染 | ⬜ 接口已留（`murasame/render/`） |
| 语音（ASR / TTS） | ⬜ 接口已留（`murasame/voice/`） |
| QQ / OOPZ | ⬜ 接口已留（`murasame/frontends/`） |
| 桌宠窗口 / 托盘 / 设置 | ⬜ 待做 |

## 快速开始

需要 Python 3.11+（核心链路只用标准库，3.15 也能跑）。

```powershell
cd D:\MurasamePet

# 不需要 API Key，先看整条链路
python -m murasame --mock

# 用 DeepSeek：复制配置并设置 Key
Copy-Item config.example.toml config.toml
$env:DEEPSEEK_API_KEY = "sk-..."
python -m murasame
```

CLI 命令：

```
/help              显示帮助
/state             当前状态
/stats             记忆统计
/memories          列出长期记忆
/recall <词>       测试召回
/loops             列出未完事项
/forget <词|id>    删除匹配的长期记忆
/consolidate       立即整理新增对话
/quit              退出
```

非交互：

```powershell
python -m murasame --mock --once "你好"
python -m murasame --consolidate
python -m murasame --mock --stats
```

## 准备情绪参考音

规范见 [docs/refs.md](docs/refs.md)：日语、2–10 秒、32 kHz 单声道、峰值 -6~-1 dBFS、逐字转写。
把 wav 放进 `refs/`，清单写成 `refs/manifest.json`，然后自检：

```powershell
python tools/check_refs.py refs
```

## 桌宠窗口

需要 Python 3.12 的 `.venv`（已装好 PyQt6 + live2d-py）：

```powershell
D:\MurasamePet\.venv\Scripts\python.exe -m murasame --mock --gui
# 有 DeepSeek Key 时去掉 --mock
```

- 左键拖动，右键菜单：说话 / 立即整理记忆 / 调试表情 / 隐藏 / 退出
- 双击角色打开输入框（回车发送，Esc 取消）
- 托盘图标有同样的菜单
- 模型放在 `assets/murasame/`（版权归原作者，本仓库不提交）

## 一键启动（推荐）

```powershell
# 自动启动 GPT-SoVITS（9880）并等待就绪，然后打开桌宠
start_all.bat

# 没有 Key / 只想测试界面
start_all_mock.bat

# 只停 TTS 服务
stop_tts.bat
```

没有 `DEEPSEEK_API_KEY` 时 `start_all.bat` 会自动用 Mock 启动；进入桌宠后可以在
「设置 → 对话 → 修改 API Key」里直接填，保存后立即切换到真实 DeepSeek，不需要重启。

## 语音（可选）

也可以手动分两个终端启动。先按 v4 配置启动 GPT-SoVITS（`config.toml` 里 `tts.enabled = true`）：

```powershell
powershell -ExecutionPolicy Bypass -File tools/start_tts.ps1
# 等价于：
# cd D:\GPT-SoVITS...; runtime\python.exe api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer_v4_murasame.yaml
```

然后打开桌宠，她就会逐句合成并驱动口型：

```powershell
D:\MurasamePet\.venv\Scripts\python.exe -m murasame --gui
```

`sample_steps` 在 `config.toml` 的 `[tts]` 里：32 质量最好、16 折中、8 更快。

实测（后台游戏占用 GPU 时）：16 步约 30 秒/句，8 步约 9–12 秒/句；GPU 空闲时会快很多。
觉得慢就在「设置 → 语音」里把采样步数降到 8，或先关掉游戏再说话。
同一个情绪的同句台词会命中本地缓存（`data/tts_cache/`），重复说时几乎瞬间返回。

官方 `api_v2.py` 只有一个 `prompt_cache`，换情绪参考音会重算；用
`tools/gsv_multiref_server.py`（在 GPT-SoVITS 环境里运行）可按参考音缓存，切换几乎零成本。
没有 sounddevice 时自动退回 Windows 的 `winsound`，两者都没有则安静跑文字链路。

## 数据与隐私

```
data/
  raw/YYYY-MM-DD.jsonl   当天原文（只追加）
  longterm.jsonl         长期记忆（带证据、来源、状态）
  open_loops.json        未完事项
  summary/YYYY-MM-DD.md  当天摘要（人可读）
  state.json             整理进度 + 每天处理到哪条消息（cursor）
```

- 原文 7 天后 gzip，90 天后删除（`config.toml` 可改）；gzip 后仍可被增量整理读取。
- 每 8 轮 / 空闲 3 分钟 / 启动 / 退出都会后台增量整理；不再需要“睡觉”。
- `encrypt = true` 时全部用 Windows DPAPI 加密；**换机器/重装系统会解不开**，重要内容请先导出。
- `data/`、`config.toml`、模型与参考音都不进 git。

## 目录

```
murasame/
  app.py            核心：对话、状态、记忆整理
  protocol.py       逐句输出协议
  state.py          状态机
  llm/              DeepSeek / Mock 后端
  memory/           存储、召回、整理、DPAPI
  render/           渲染接口（以后接 live2d-py）
  voice/            语音接口（以后接 whisper / GPT-SoVITS）
  frontends/        平台适配接口（以后接 QQ / OOPZ）
```

设计细节见 [docs/DESIGN.md](docs/DESIGN.md)，待办与优先级见 [docs/BACKLOG.md](docs/BACKLOG.md)。

## 边界

- 仓库**不包含**任何角色模型、贴图、语音与参考音频；丛雨素材请自行准备并遵守其授权。
- 只借鉴了其他项目的**设计思路**，没有复制其代码。
