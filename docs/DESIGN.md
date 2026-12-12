# 设计文档

## 1. 目标与非目标

**目标**：一个本地运行的丛雨桌宠，能听、能说、能记住主人、能自己整理记忆，并在空闲时"睡觉"。

**非目标**（至少现在不做）：
- 不追求全离线：对话走后端 DeepSeek。
- 不做多角色、多用户系统。
- 不做工程 Agent（写代码、跑任务）。
- 不把 LLM 的自由发挥当作事实依据。

## 2. 分层

```
┌──────────────────────────────────────────────┐
│ 表现层   render/（Live2D，以后接）             │
│          frontends/（QQ / OOPZ，以后接）       │
├──────────────────────────────────────────────┤
│ 核心层   app.py  对话编排 / 状态机 / 睡觉      │
│          protocol.py  逐句协议                 │
│          memory/  存储 / 召回 / 整理           │
├──────────────────────────────────────────────┤
│ 接入层   llm/（DeepSeek、Mock）                │
│          voice/（ASR、TTS，以后接）            │
└──────────────────────────────────────────────┘
```

核心层不导入任何 UI/平台库；表现层只通过 `Renderer` / `Frontend` 接口与核心交互。
这样 Live2D、语音、QQ 都可以后接，且可以单独替换。

## 3. 一轮对话

```
输入文本
  → 写原文（raw/当天.jsonl）
  → 组装 system：人设 + 【记忆】+【未完事项】
  → 组装 messages：system + 最近 24 条 + 当前输入
  → 流式请求 DeepSeek
  → 按行解析 [情绪] 日文 | 中文
  → 每句：状态 thinking→speaking，交给 Renderer/（以后 TTS）
  → 整轮结束：assistant 全文写原文，状态回 idle
```

要点：
- **按行流式处理**，第一句不必等整段回复；
- 解析失败的行直接丢弃，不影响其它句子；
- 出错时状态 `thinking → error → idle`，用户消息已落盘不会丢。

## 4. 状态机

```
idle ⇄ listening
idle → thinking → speaking → idle
idle → sleeping → idle
任意 → error → idle
```

`state.py` 里显式列出合法转移，非法转移抛异常。
以后 Live2D 的 `on_state` 就挂在这里。

## 5. 记忆模型

| 文件 | 内容 | 生命周期 |
|---|---|---|
| `raw/YYYY-MM-DD.jsonl` | 每条消息：id / ts / role / text | 7 天后 gzip，90 天后删除 |
| `longterm.jsonl` | 记忆：id / kind / text / evidence / importance / emotion / date / source_ids / status | 长期，可合并、可删除 |
| `open_loops.json` | 未完事项：id / text / due / status | 到期提醒，完成后关闭 |
| `summary/YYYY-MM-DD.md` | 人读的当天摘要 | 长期 |
| `state.json` | 已整理日期，保证幂等 | 长期 |

记忆类型只允许四种：`fact`（事实）、`preference`（喜好）、`event`（事件）、`relationship`（关系）。

## 6. 记忆生命周期

**白天**：只写原文，不做任何提炼——快、不会因为 LLM 波动丢数据。

**睡觉时（整理）**：
1. 取一天原文（默认最近一个未整理的日子）；
2. 只把「用户」行作为事实依据，「丛雨」行仅作语境；
3. 模型输出严格 JSON：memories / open_loops / summary；
4. **证据校验**：`evidence` 必须是当天用户原话的子串，否则丢弃；
5. 按指纹去重：已存在的只强化 `importance`，不重复写入；
6. 写摘要、标记该天已整理、轮转旧文件；
7. 任一步失败 → 不标记，原文不动，下次重跑。

**召回（聊天时）**：
- 关键词：中文二元组 + 英文词；
- BM25 + `0.25 × importance` + `0.15 × 新近度`；
- 只取 `status=active`，取前 5 条；
- 到期的未完事项单独注入，最多 1-2 条。

## 7. "睡觉"状态机

```
触发：手动 /sleep，或（以后）空闲且落在 02:00-05:00
进入：idle → sleeping，关麦、停 TTS、闭眼 + Zzz
执行：整理一天 → 合并去重 → 写摘要 → 轮转
打断：用户说话/点击 → 保存进度 → 醒来，下次续跑
失败：状态 sleeping → error → idle，原文保留
```

整理必须**幂等**：按天标记 + 按指纹去重，重复跑不会写两遍。

## 8. 接口契约

| 接口 | 位置 | 以后接什么 |
|---|---|---|
| `ChatBackend.stream/complete` | `llm/base.py` | DeepSeek（已实现）、本地模型（可选） |
| `Renderer.on_state/say` | `render/base.py` | live2d-py：表情、动作、口型、气泡 |
| `ASR.transcribe` | `voice/base.py` | faster-whisper large-v3-turbo / SenseVoice |
| `TTS.synthesize` | `voice/base.py` | GPT-SoVITS v4（按情绪换参考音） |
| `Frontend.start/send` | `frontends/base.py` | NapCat(QQ)、oopz-sdk(OOPZ) |

## 9. 配置

`config.toml`（从 `config.example.toml` 复制，不进 git）：路径、模型、Key 的环境变量名、记忆窗口、是否加密、睡觉时段。

## 10. 已定技术决策

| 项 | 决定 |
|---|---|
| 对话 | 只走 DeepSeek 云端 |
| 语音合成 | GPT-SoVITS v4（`D:\Murasame` 权重），逐句合成 |
| 语音识别 | faster-whisper large-v3-turbo（GPU，和 TTS 串行） |
| 渲染 | live2d-py + QOpenGLWidget，透明置顶窗口 |
| 平台 | 先 QQ 小号（NapCat），OOPZ 以后用 OneBot 桥 |
| 记忆 | 7 天热存 + 90 天归档；长期记忆结构化；睡觉整理 |
| 隐私 | 默认明文（便于查看），可一键改 DPAPI；密钥只走环境变量 |

## 11. 里程碑

| 阶段 | 内容 | 验收 |
|---|---|---|
| M1 ✅ | 文字链路：协议、DeepSeek、记忆、睡觉、CLI | 27 个单测通过；mock 下聊天→睡觉→记忆可查 |
| M2 | 语音：whisper 输入 + v4 输出 + 口型 + 打断 | TTS 客户端/播放/包络/多参考音缓存已实现；whisper 与实机 v4 待接 |
| M3 | 桌宠窗口 + Live2D + 托盘 + 输入框 | ✅ 透明置顶窗口、拖拽、右键菜单、托盘、双击输入；表情已按截图标定 |
| M4 | 睡觉自动化、记忆查看器、屏幕感知 | 连续聊 200 轮不崩、能记住十天前的事 |
| M5 | QQ（NapCat），OOPZ（OneBot 桥） | 群里 @ 她能回，私聊能续上下文 |

## 12. 参考音预热

参考音的预热只算特征（HuBERT 语义 + SV 音色嵌入 + 文本 BERT），不算模型：
每条约 50–200 ms（GPU），缓存后常驻内存不到 1 MB，几乎不占显存。

| 参考音数量 | 启动额外耗时 | 显存增量 | 建议 |
|---|---|---|---|
| 6 条（每情绪 1 条） | < 2 s | ~0 | 最低配置 |
| **12 条（每情绪 2 条）** | **2–4 s** | **~0** | **推荐，8 GB 完全够** |
| 24 条 | 5–8 s | ~0 | 仍可行，按需懒加载 |

结论：**能预热的都预热**，瓶颈不在显存，而在启动时间。
前提是把 `TTS.py` 的单条 `prompt_cache` 改成按参考音路径缓存（待实现）。

## 13. 时间、节日与主动互动

**时间上下文**（`time_context.py`）
- 每次请求都把「日期 + 星期 + 时段」写进 system prompt，所以她能直接回答"现在几点"；
- 节日：公历固定日 + 日本节分/七夕/盂兰盆 + 农历春节/元宵/端午/中秋/重阳/除夕（`lunardate` 可选，没装就跳过农历）。

**主动说话**（`proactive.py`）
- 只在空闲、08:00–23:00、距上次主动开口 ≥90 分钟时触发；
- 优先级：节日 > 时段问候 > 长时间沉默（≥3 小时）；
- 每个 key 一天只触发一次，状态落盘在 `data/proactive.json`。

**点击互动**（`gui/tap.py`）
- 按身高比例分五段：头发 / 脸 / 胸口 / 裙摆 / 腿；
- 点击触发对应动作组（Taphair / Tapface / …）+ 一句反应（走 LLM）；
- 在头发区域横向拖动超过 60px 视为"摸头"；
- 动作播放 4 秒后自动回 Idle，避免循环动作卡住。

**情绪与音效**（`protocol.py` / `voice/sfx.py`）
- 十种情绪：neutral / happy / sad / angry / surprised / bashful / flustered / puzzled / kittenish / yielding；
- 纯笑声、哭声、尖叫不进参考音，放 `refs/sfx/`，由模型输出 `| laugh` 这类第三段标签触发；
- 表情只有 7 个，情绪多于表情时共用（如 sad / puzzled / yielding 都用 exp3）。

## 14. 未决问题

1. 情绪参考音：10 类 44 条已收录并校对，`refs/manifest.json` 共 41 条（音效 3 条除外）。
2. `exp1`~`exp7` 已用截图确认（见 `gui/presets.py`）。
3. 睡觉时是否保留全局唤醒词（默认关麦）。
4. 原文加密是否在正式使用前就打开。
