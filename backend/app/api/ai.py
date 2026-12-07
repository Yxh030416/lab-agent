"""AI 助手接口（SSE 流式）"""
from __future__ import annotations

import json
from typing import Any, List

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.ai import graph as agent

router = APIRouter(prefix="/ai", tags=["AI 助手"])


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    history: List[ChatMessage] = []
    confirmed: bool = False


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat")
def chat(
    req: ChatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """流式对话。事件：status / tool_start / tool_end / token / done / error"""

    def gen():
        history = [{"role": m.role, "content": m.content} for m in req.history]
        for evt in agent.run_agent(
            db=db, user_id=user.id, message=req.message, history=history, confirmed=req.confirmed
        ):
            yield _sse(evt["event"], evt["data"])

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
