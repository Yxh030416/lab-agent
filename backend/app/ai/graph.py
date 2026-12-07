"""
Agent 编排（原生工具调用循环）
=============================

流程：
    用户输入
      → 检索知识库，拼进 system prompt
      → 模型判断：直接回答 or 调用工具
      → 执行工具（写操作需 confirmed=True）
      → 结果回填给模型
      → 循环直到给出最终回答（最多 MAX_ROUNDS 轮）

设计要点：
1. MAX_ROUNDS 兜底，防模型反复调用工具
2. 写操作守卫在 execute 层做最后一道拦截
3. 每次工具调用都产出事件，供 SSE 推给前端
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from typing import Any, Dict, Generator, List

from openai import OpenAI
from sqlalchemy.orm import Session

from app.ai import rag, tools

MAX_ROUNDS = int(os.getenv("LLM_MAX_TOOL_ROUNDS", "4"))

SYSTEM_PROMPT = """你是高校实验室预约助手。目标：用最少的轮次帮用户把预约办成。

【今天是】{today}（周{weekday}）

【必须遵守】
1. 规则类问题（开放时间/预约规则/设备要求/审核流程）以【知识库片段】为准；知识库里没有就直说“我不确定，建议联系管理员”，不要编。
2. 实时类问题（某天有没有空位、某时段是否被占）必须调用工具查询，不能靠知识库回答。
3. 信息不全时先追问（日期、时段、人数、用途），一次最多问两个关键信息，不要猜。
4. create_booking 是写操作：必须先复述「实验室+日期+时段+用途」并得到用户明确同意，才能调用。
5. 回答要短：结论放最前面，理由和细节放后面。不要用大段客套话。
6. 如果工具返回 ok=false，如实告诉用户原因，不要假装成功。"""


def _client() -> OpenAI:
    return OpenAI(
        api_key=os.getenv("OPENAI_API_KEY", ""),
        base_url=os.getenv("OPENAI_BASE_URL") or None,
    )


def _model() -> str:
    return os.getenv("LLM_MODEL", "gpt-4o-mini")


def _system_message(user_message: str) -> str:
    today = date.today()
    weekday = "一二三四五六日"[today.weekday()]
    ctx = rag.build_rule_context(user_message)
    return SYSTEM_PROMPT.format(today=today.isoformat(), weekday=weekday) + f"\n\n【知识库片段】\n{ctx}"


def _has_llm() -> bool:
    key = os.getenv("OPENAI_API_KEY", "")
    return bool(key) and not key.startswith("sk-your-key") and len(key) > 20


def run_agent(
    db: Session, user_id: int, message: str, history: List[Dict[str, str]], confirmed: bool
) -> Generator[Dict[str, Any], None, None]:
    """统一入口：有 LLM key 走大模型版，没有则降级到本地规则版。

    两条链路使用同一套 RAG、工具与业务服务，产出的事件流格式完全一致，
    所以前端不需要区分。
    """
    if _has_llm():
        yield from run_stream(db, user_id, message, history, confirmed)
    else:
        from app.ai import local_agent
        yield from local_agent.run_stream(db, user_id, message, history, confirmed)


def run_stream(
    db: Session, user_id: int, message: str, history: List[Dict[str, str]], confirmed: bool
) -> Generator[Dict[str, Any], None, None]:
    """流式执行 Agent（大模型版），逐条 yield 事件字典。"""
    client = _client()
    model = _model()

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _system_message(message)},
    ]
    for h in history[-6:]:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": message})

    yield {"event": "status", "data": {"text": "正在检索知识库与业务数据…"}}

    for round_no in range(MAX_ROUNDS):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools.TOOLS_SCHEMA,
                temperature=0.2,
            )
        except Exception as e:  # noqa: BLE001
            # 大模型不可用时自动降级到本地引擎，保证演示不中断
            yield {"event": "status", "data": {"text": "大模型不可用，已切换到本地规则引擎…"}}
            from app.ai import local_agent
            yield from local_agent.run_stream(db, user_id, message, history, confirmed)
            return

        msg = resp.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None)

        # ---- 没有工具调用 = 最终回答
        if not tool_calls:
            content = msg.content or ""
            yield {"event": "token", "data": {"text": content}}
            yield {"event": "done", "data": {"ok": True, "rounds": round_no}}
            return

        # ---- 有工具调用：全部执行后回填
        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in tool_calls
            ],
        })

        # 模型可能先说话再调工具
        if msg.content:
            yield {"event": "token", "data": {"text": msg.content + "\n"}}

        for tc in tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            yield {"event": "tool_start", "data": {"name": name, "args": args}}

            # 写操作守卫
            if name in tools.WRITE_TOOLS and not confirmed:
                result = {
                    "ok": False,
                    "need_confirm": True,
                    "error": "用户尚未确认。请先复述预约信息并等待用户同意，不要直接创建。",
                }
            else:
                result = tools.dispatch(name, args, db=db, user_id=user_id)

            yield {"event": "tool_end", "data": {"name": name, "result": result}}

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, ensure_ascii=False),
            })

    yield {"event": "token", "data": {"text": "\n（已达到工具调用上限，请补充更明确的信息后重试。）"}}
    yield {"event": "done", "data": {"ok": False, "reason": "max_rounds"}}
