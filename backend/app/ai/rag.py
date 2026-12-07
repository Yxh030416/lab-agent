"""
RAG 知识库（轻量版，不依赖重型向量库）
=====================================

为了「开箱即跑、不需要下载向量模型」，这个实现用：
    中文分词 + BM25 风格的词频检索

这仍然是「检索增强生成」的核心思路：把规则文档切块 → 检索相关块 → 注入 prompt。
工程上足够支撑规则类问答，且零外部依赖、毫秒级响应。

如果想换成向量检索（bge + ChromaDB），替换 retrieve() 的实现即可，接口不变。
"""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

KNOWLEDGE_FILE = Path(__file__).resolve().parents[3] / "docs" / "KNOWLEDGE.md"

# 领域同义词：把用户的说法映射到文档里的说法，提升召回
SYNONYMS = {
    "关门": "开放时间 闭馆",
    "开门": "开放时间",
    "几点": "开放时间 时间",
    "多久": "时长 最长 最短",
    "预约": "预约 规则",
    "取消": "取消 违约",
    "爽约": "违约",
    "迟到": "违约",
    "审核": "审核 待审核",
    "通过": "通过 审核",
    "拒绝": "拒绝 审核",
    "设备": "设备 使用",
    "仪器": "设备",
    "培训": "培训",
    "赔偿": "赔偿 维修",
    "赔钱": "赔偿 维修",
    "损坏": "损坏 赔偿",
    "提前": "提前",
    "最多": "最多 最长",
    "人数": "人数 容纳",
}

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")


def _tokenize(text: str) -> List[str]:
    """按单字 + 连续英文数字切分（中文单字切分对短规则文本效果稳定）。"""
    tokens = _TOKEN_RE.findall(text.lower())
    # 中文双字组合（提升"开放时间"这类词的权重）
    bigrams = [tokens[i] + tokens[i + 1] for i in range(len(tokens) - 1)
               if len(tokens[i]) == 1 and len(tokens[i + 1]) == 1]
    return tokens + bigrams


def _split_chunks(text: str) -> List[Dict[str, str]]:
    """按 markdown 标题切块。"""
    chunks: List[Dict[str, str]] = []
    section = "通用"
    buf: List[str] = []

    def flush():
        content = "\n".join(buf).strip()
        if content:
            chunks.append({"section": section, "content": content})

    for line in text.splitlines():
        if line.startswith("#"):
            flush()
            buf = []
            section = line.lstrip("#").strip() or "通用"
        else:
            buf.append(line)
    flush()
    return chunks


_CACHE: Dict[str, Any] = {"mtime": None, "chunks": [], "df": Counter()}


def _load() -> List[Dict[str, str]]:
    if not KNOWLEDGE_FILE.exists():
        return []
    mtime = KNOWLEDGE_FILE.stat().st_mtime
    if _CACHE["mtime"] == mtime and _CACHE["chunks"]:
        return _CACHE["chunks"]

    chunks = _split_chunks(KNOWLEDGE_FILE.read_text(encoding="utf-8"))
    for c in chunks:
        c["_tokens"] = _tokenize(c["content"] + c["section"])

    df = Counter()
    for c in chunks:
        df.update(set(c["_tokens"]))

    _CACHE.update({"mtime": mtime, "chunks": chunks, "df": df})
    return chunks


def retrieve(query: str, k: int = 3) -> List[Dict[str, Any]]:
    """BM25 风格检索，返回最相关的 k 个规则片段。"""
    chunks = _load()
    if not chunks:
        return []

    expanded = query
    for key, val in SYNONYMS.items():
        if key in query:
            expanded += " " + val

    q_tokens = _tokenize(expanded)
    if not q_tokens:
        return []

    df = _CACHE["df"]
    n = len(chunks)
    avg_len = sum(len(c["_tokens"]) for c in chunks) / max(n, 1)
    k1, b = 1.5, 0.75

    scored = []
    for c in chunks:
        tf = Counter(c["_tokens"])
        score = 0.0
        for t in set(q_tokens):
            if t not in tf:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            denom = tf[t] + k1 * (1 - b + b * len(c["_tokens"]) / avg_len)
            score += idf * (tf[t] * (k1 + 1)) / denom
        # 标题命中加权
        if any(t in c["section"] for t in q_tokens if len(t) > 1):
            score *= 1.3
        if score > 0:
            scored.append((score, c))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {"section": c["section"], "content": c["content"], "score": round(s, 3)}
        for s, c in scored[:k]
    ]


def build_rule_context(query: str, k: int = 3) -> str:
    """把检索结果拼成注入 prompt 的上下文。"""
    hits = retrieve(query, k=k)
    if not hits:
        return "（知识库中未检索到相关规则。请如实说明不清楚，并建议联系管理员，不要编造。）"

    lines = ["以下是知识库中检索到的规则，回答必须以此为准："]
    for i, h in enumerate(hits, 1):
        lines.append(f"\n[{i}] 《{h['section']}》\n{h['content']}")
    return "\n".join(lines)


def stats() -> Dict[str, int]:
    chunks = _load()
    return {"chunks": len(chunks), "sections": len({c["section"] for c in chunks})}
