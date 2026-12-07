"""
SSE 流式输出（过程可见）
========================
为什么不用 EventSource：
    EventSource 只支持 GET，无法携带 JWT；这里用 POST + fetch + ReadableStream 手动解析。

事件类型：
    status     → 阶段提示（“正在查询空闲时段…”）
    tool_start → 开始调用某工具
    tool_end   → 工具返回
    token      → 文本增量
    done       → 结束
    error      → 异常
"""
from __future__ import annotations

import json
from typing import AsyncGenerator, Any, Dict

from fastapi.responses import StreamingResponse

from app.ai import graph as agent_graph


def _sse(event: str, data: Any) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


async def stream_chat(db, user_id: int, message: str, confirmed: bool = False) -> AsyncGenerator[str, None]:
    """把 LangGraph 的执行过程转成 SSE 事件流。"""
    app = agent_graph.build_graph(db, user_id)

    try:
        yield _sse("status", {"text": "正在理解你的需求…"})

        async for evt in app.astream_events(
            {
                "messages": [("user", message)],
                "user_id": user_id,
                "confirmed": confirmed,
                "tool_rounds": 0,
            },
            version="v2",
        ):
            kind = evt.get("event")

            # 工具开始
            if kind == "on_tool_start":
                yield _sse("tool_start", {
                    "name": evt.get("name"),
                    "input": evt.get("data", {}).get("input"),
                })

            # 工具结束
            elif kind == "on_tool_end":
                output = evt.get("data", {}).get("output")
                yield _sse("tool_end", {
                    "name": evt.get("name"),
                    "output": str(output)[:800],
                })

            # 模型流式输出
            elif kind == "on_chat_model_stream":
                chunk = evt.get("data", {}).get("chunk")
                text = getattr(chunk, "content", "") or ""
                if text:
                    yield _sse("token", {"text": text})

        yield _sse("done", {"ok": True})

    except Exception as e:  # noqa: BLE001
        yield _sse("error", {"message": f"{type(e).__name__}: {e}"})


def sse_response(db, user_id: int, message: str, confirmed: bool) -> StreamingResponse:
    return StreamingResponse(
        stream_chat(db, user_id, message, confirmed),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",   # nginx 下关闭缓冲，否则流式会攒批
        },
    )
