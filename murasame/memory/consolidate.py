"""记忆整理：增量读取新增对话，提取长期记忆与未完事项。

一次只处理一天（或最多 consolidate_max_days 天）的 cursor 之后的新消息；
失败时不移动 cursor，下次继续。原来的“睡觉”只是触发时机之一，现在由
每 N 轮 / 空闲 / 启动 / 退出后台触发。
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from ..llm.base import ChatBackend
from .models import MemoryRecord, OpenLoop, now_iso
from .recall import parse_due
from .store import MemoryStore

KINDS = {"fact", "preference", "event", "relationship"}
_ROLES = {"user": "用户", "assistant": "丛雨"}

SYSTEM_PROMPT = """你是记忆整理器，负责把一段新增对话提炼成长期记忆。
只提取"用户"（主人）亲口说出的、值得长期记住的内容。

规则：
1. 只依据标注为「用户」的行；标注为「丛雨」的行只是语境，不能当作事实依据。
2. 每条记忆必须附 evidence：用户原话片段（10-30 字），照抄，不改写。
3. 禁止通用废话，例如"用户喜欢聊天""用户性格开朗"。
4. kind 只能是 fact / preference / event / relationship。
5. importance 取 0-1：稳定档案（姓名、生日、职业、长期喜好）≥0.7；一次性小事 ≤0.4。
6. 未来要做的事放进 open_loops，due 用 YYYY-MM-DD，不确定就写 null。
7. 如果给了已有摘要，summary 要合并旧摘要和这次新增内容，不要丢掉旧信息。
8. 只输出 JSON，不要代码块、不要解释。

输出格式：
{"memories":[{"kind":"fact","text":"...","evidence":"...","importance":0.7,"emotion":"neutral"}],
 "open_loops":[{"text":"...","due":"2026-12-01"}],
 "summary":"2-3 句中文摘要"}
"""


class ConsolidationError(RuntimeError):
    pass


@dataclass
class ConsolidationResult:
    day: str
    added: int = 0
    merged: int = 0
    loops_added: int = 0
    summary_path: Path | None = None
    memories: list[MemoryRecord] = field(default_factory=list)


def _transcript(messages) -> str:
    lines = []
    for message in messages:
        speaker = _ROLES.get(message.role, message.role)
        lines.append(f"- {speaker}: {message.text}")
    return "\n".join(lines)


def _extract_json(raw: str) -> dict:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ConsolidationError("模型没有返回 JSON")
    try:
        payload = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ConsolidationError(f"JSON 解析失败: {exc}") from exc
    if not isinstance(payload, dict):
        raise ConsolidationError("JSON 顶层必须是对象")
    return payload


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _build_records(day: str, payload: dict, messages, transcript: str) -> list[MemoryRecord]:
    records: list[MemoryRecord] = []
    for item in payload.get("memories", []) or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", "")).strip()
        text = _normalize(str(item.get("text", "")))
        evidence = _normalize(str(item.get("evidence", "")))
        if kind not in KINDS or not (2 <= len(text) <= 200) or not evidence:
            continue
        if evidence not in transcript:
            continue  # 原话对不上，说明是编的
        try:
            importance = max(0.0, min(1.0, float(item.get("importance", 0.5))))
        except (TypeError, ValueError):
            importance = 0.5
        emotion = str(item.get("emotion", "neutral")).strip() or "neutral"
        source_ids = [
            message.id
            for message in messages
            if message.role == "user" and evidence in _normalize(message.text)
        ]
        digest = hashlib.blake2b(
            (kind + "|" + text.lower()).encode("utf-8"), digest_size=8
        ).hexdigest()
        records.append(
            MemoryRecord(
                id=digest,
                kind=kind,
                text=text,
                evidence=evidence,
                importance=importance,
                emotion=emotion,
                date=day,
                source_ids=source_ids,
                updated=now_iso(),
            )
        )
    return records


def _build_loops(payload: dict) -> list[OpenLoop]:
    loops: list[OpenLoop] = []
    for item in payload.get("open_loops", []) or []:
        if isinstance(item, str):
            text, due = item, None
        elif isinstance(item, dict):
            text, due = str(item.get("text", "")), parse_due(item.get("due"))
        else:
            continue
        text = _normalize(text)
        if not (2 <= len(text) <= 200):
            continue
        digest = hashlib.blake2b(text.lower().encode("utf-8"), digest_size=8).hexdigest()
        loops.append(OpenLoop(id=digest, text=text, due=due, created=now_iso()))
    return loops


def _summary_markdown(day: str, payload: dict, records: list[MemoryRecord], loops: list[OpenLoop]) -> str:
    lines = [f"# {day}", "", str(payload.get("summary", "")).strip() or "（无摘要）", ""]
    if records:
        lines.append("## 新增记忆")
        for record in records:
            lines.append(f"- [{record.kind}] {record.text}（依据：{record.evidence}）")
        lines.append("")
    if loops:
        lines.append("## 未完事项")
        for loop in loops:
            suffix = f"（约 {loop.due}）" if loop.due else ""
            lines.append(f"- {loop.text}{suffix}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def consolidate(store: MemoryStore, backend: ChatBackend, day: str | None = None) -> ConsolidationResult:
    if day is None:
        pending = store.unconsolidated_days()
        if not pending:
            raise ConsolidationError("没有待整理的日子")
        day = pending[-1]

    if store.is_consolidated(day):
        raise ConsolidationError(f"{day} 已经整理过")

    messages = store.read_day(day)
    if not messages:
        raise ConsolidationError(f"{day} 没有对话记录")

    transcript = _transcript(messages)
    raw = backend.complete(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"日期：{day}\n\n{transcript}"},
        ]
    )
    payload = _extract_json(raw)

    records = _build_records(day, payload, messages, transcript)
    loops = _build_loops(payload)

    added, merged = store.upsert_records(records)
    loops_added = store.upsert_loops(loops)
    summary_path = store.write_summary(day, _summary_markdown(day, payload, records, loops))
    store.set_cursor(day, messages[-1].id)
    store.mark_consolidated(day)
    store.rotate()

    return ConsolidationResult(
        day=day,
        added=added,
        merged=merged,
        loops_added=loops_added,
        summary_path=summary_path,
        memories=records,
    )


@dataclass
class PendingResult:
    days: list[str] = field(default_factory=list)
    added: int = 0
    merged: int = 0
    loops_added: int = 0
    results: list[ConsolidationResult] = field(default_factory=list)


def _new_messages(store: MemoryStore, day: str):
    messages = store.read_day(day)
    cursor = store.cursor(day)
    if cursor:
        for index, message in enumerate(messages):
            if message.id == cursor:
                return messages[index + 1:], messages
    if store.is_consolidated(day):
        # 旧版本没有 cursor：已经整理过的一天不再重跑，避免重复记忆。
        return [], messages
    return messages, messages


def consolidate_pending(
    store: MemoryStore,
    backend: ChatBackend,
    *,
    force: bool = False,
    min_new: int = 1,
    max_days: int = 3,
) -> PendingResult:
    """只整理 cursor 之后的新消息，不要求整天的数据。

    force=True 时忽略 min_new（启动/退出补整理用）；否则至少攒够 min_new 条。
    max_days 限制一次最多处理几天，避免长时间后台占用。
    """

    pending: list[tuple[str, list, list]] = []
    for day in store.days():
        new_messages, all_messages = _new_messages(store, day)
        if not new_messages:
            continue
        if not force and len(new_messages) < min_new:
            continue
        pending.append((day, new_messages, all_messages))

    if not pending:
        raise ConsolidationError("没有待整理的新对话")

    result = PendingResult()
    for day, messages, all_messages in pending[-max_days:]:
        previous = store.read_summary(day).strip()
        transcript = _transcript(messages)
        prompt = f"日期：{day}\n\n"
        if previous:
            prompt += f"已有摘要：\n{previous}\n\n"
        prompt += f"只整理下面这段新增对话：\n{transcript}"

        raw = backend.complete(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
        )
        payload = _extract_json(raw)
        records = _build_records(day, payload, messages, transcript)
        loops = _build_loops(payload)

        added, merged = store.upsert_records(records)
        loops_added = store.upsert_loops(loops)
        summary_path = store.write_summary(day, _summary_markdown(day, payload, records, loops))
        store.set_cursor(day, messages[-1].id)
        if messages[-1].id == all_messages[-1].id and day != date.today().isoformat():
            store.mark_consolidated(day)

        result.days.append(day)
        result.added += added
        result.merged += merged
        result.loops_added += loops_added
        result.results.append(
            ConsolidationResult(
                day=day,
                added=added,
                merged=merged,
                loops_added=loops_added,
                summary_path=summary_path,
                memories=records,
            )
        )

    store.rotate()
    return result
