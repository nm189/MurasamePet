"""长期记忆召回：关键词（中文二元组）+ BM25 + 重要度 + 新近度。"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, datetime

from .models import MemoryRecord, OpenLoop

_ASCII = re.compile(r"[a-z0-9_]+")
_CJK = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text: str) -> list[str]:
    lowered = text.lower()
    tokens = _ASCII.findall(lowered)
    for run in _CJK.findall(lowered):
        tokens.append(run)
        tokens.extend(run[index:index + 2] for index in range(len(run) - 1))
    return tokens


def _bm25_scores(query: list[str], docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    total = len(docs)
    average = sum(len(doc) for doc in docs) / total if total else 1.0
    document_frequency: Counter[str] = Counter()
    for doc in docs:
        document_frequency.update(set(doc))
    scores: list[float] = []
    for doc in docs:
        frequencies = Counter(doc)
        score = 0.0
        for term in query:
            if term not in frequencies:
                continue
            df = document_frequency[term]
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            tf = frequencies[term]
            score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(doc) / average))
        scores.append(score)
    return scores


def _days_since(stamp: str) -> float:
    try:
        then = date.fromisoformat(stamp[:10])
    except ValueError:
        return 365.0
    return max(0.0, (date.today() - then).days)


def recall(query: str, records: list[MemoryRecord], k: int = 5) -> list[MemoryRecord]:
    active = [record for record in records if record.status == "active"]
    if not active or not query.strip():
        return []
    query_tokens = tokenize(query)
    if not query_tokens:
        return []
    docs = [tokenize(record.text + " " + record.evidence) for record in active]
    base = _bm25_scores(query_tokens, docs)
    ranked: list[tuple[float, MemoryRecord]] = []
    for record, keyword_score in zip(active, base):
        if keyword_score <= 0:
            continue
        recency = 2 ** (-_days_since(record.date) / 30)
        score = keyword_score + 0.25 * record.importance + 0.15 * recency
        ranked.append((score, record))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [record for _, record in ranked[:k]]


def due_open_loops(loops: list[OpenLoop], today: date | None = None) -> list[OpenLoop]:
    today = today or date.today()
    return [loop for loop in loops if loop.is_due(today)]


def format_memory_block(memories: list[MemoryRecord], loops: list[OpenLoop]) -> str:
    if not memories and not loops:
        return ""
    lines = ["【记忆】（可能不完整，没写过的事不要编）"]
    for record in memories:
        lines.append(f"- {record.date} [{record.kind}] {record.text}")
    if loops:
        lines.append("【未完事项】")
        for loop in loops:
            suffix = f"（约 {loop.due}）" if loop.due else ""
            lines.append(f"- {loop.text}{suffix}")
    return "\n".join(lines)


def parse_due(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        datetime.strptime(value[:10], "%Y-%m-%d")
    except ValueError:
        return None
    return value[:10]
