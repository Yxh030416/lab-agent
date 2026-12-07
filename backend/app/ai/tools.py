"""
工具定义（Function Calling）
============================

原则：
1. 只读工具（查询/推荐）可直接调用
2. 写操作（create_booking）必须经过用户确认
3. 所有工具返回结构统一，模型能稳定解析
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.service import booking_service
from app.models.lab import Lab
from app.models.device import Device


TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_labs",
            "description": "列出全部实验室及其能力。用户没说清要什么实验室时先调用它。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "可选：按名称/实验类型模糊筛选，如“化学”“3D打印”"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_available_slots",
            "description": "查询某天空闲时段。这是实时数据，必须查数据库，不能靠知识库回答。",
            "parameters": {
                "type": "object",
                "properties": {
                    "day": {"type": "string", "description": "日期 YYYY-MM-DD。用户说“明天”时请换算成具体日期。"},
                    "lab_id": {"type": "integer", "description": "可选：限定实验室"},
                    "capacity": {"type": "integer", "description": "可选：最低容纳人数"},
                },
                "required": ["day"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_booking_conflict",
            "description": "校验某个具体时段是否可约。向用户承诺前调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "lab_id": {"type": "integer", "description": "实验室 ID"},
                    "day": {"type": "string", "description": "日期 YYYY-MM-DD"},
                    "start_time": {"type": "string", "description": "开始时间 HH:MM"},
                    "end_time": {"type": "string", "description": "结束时间 HH:MM"},
                },
                "required": ["lab_id", "day", "start_time", "end_time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_booking",
            "description": "创建预约（写操作）。必须等用户明确同意后再调用，调用前要先复述预约信息。",
            "parameters": {
                "type": "object",
                "properties": {
                    "lab_id": {"type": "integer", "description": "实验室 ID"},
                    "day": {"type": "string", "description": "日期 YYYY-MM-DD"},
                    "start_time": {"type": "string", "description": "开始时间 HH:MM"},
                    "end_time": {"type": "string", "description": "结束时间 HH:MM"},
                    "purpose": {"type": "string", "description": "用途说明"},
                },
                "required": ["lab_id", "day", "start_time", "end_time", "purpose"],
            },
        },
    },
]

WRITE_TOOLS = {"create_booking"}


def _parse(day: str, hhmm: str) -> datetime:
    return datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M")


# ---------------------------------------------------------------- 实现
def tool_list_labs(db: Session, keyword: Optional[str] = None) -> Dict[str, Any]:
    q = db.query(Lab).filter(Lab.status == 1)
    if keyword:
        q = q.filter((Lab.name.contains(keyword)) | (Lab.tags.contains(keyword)))
    labs = q.all()
    return {
        "ok": True,
        "count": len(labs),
        "data": [
            {"lab_id": l.id, "name": l.name, "building": l.building,
             "capacity": l.capacity, "tags": l.tags}
            for l in labs
        ],
    }


def tool_query_slots(db: Session, day: str, lab_id: Optional[int] = None,
                     capacity: Optional[int] = None) -> Dict[str, Any]:
    try:
        target = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        return {"ok": False, "error": "日期格式应为 YYYY-MM-DD"}

    slots = booking_service.find_available_slots(
        db, day=target, lab_id=lab_id, min_capacity=capacity
    )
    if not slots:
        return {"ok": True, "count": 0, "data": [], "note": "当天没有空闲时段"}
    return {"ok": True, "day": day, "count": len(slots), "data": slots[:10]}


def tool_check_conflict(db: Session, lab_id: int, day: str,
                        start_time: str, end_time: str) -> Dict[str, Any]:
    try:
        s, e = _parse(day, start_time), _parse(day, end_time)
    except ValueError:
        return {"ok": False, "error": "日期或时间格式不正确"}

    err = booking_service.validate_rules(s, e)
    if err:
        return {"ok": True, "available": False, "reason": err}

    conflict = booking_service.check_conflict(db, lab_id=lab_id, start=s, end=e)
    return {"ok": True, "available": conflict is None, "reason": conflict or ""}


def tool_create_booking(db: Session, user_id: int, lab_id: int, day: str,
                        start_time: str, end_time: str, purpose: str) -> Dict[str, Any]:
    try:
        s, e = _parse(day, start_time), _parse(day, end_time)
    except ValueError:
        return {"ok": False, "error": "日期或时间格式不正确"}

    err = booking_service.validate_rules(s, e)
    if err:
        return {"ok": False, "error": err}

    conflict = booking_service.check_conflict(db, lab_id=lab_id, start=s, end=e)
    if conflict:
        return {"ok": False, "error": conflict}

    b = booking_service.create_booking(
        db, user_id=user_id, lab_id=lab_id, start=s, end=e, purpose=purpose or "AI 助手创建", source="ai"
    )
    return {
        "ok": True,
        "booking_id": b.id,
        "message": f"已提交预约申请（#{b.id}），等待管理员审核。",
    }


def dispatch(name: str, args: Dict[str, Any], db: Session, user_id: int) -> Dict[str, Any]:
    args = {k: v for k, v in (args or {}).items() if v is not None}
    try:
        if name == "list_labs":
            return tool_list_labs(db, **args)
        if name == "query_available_slots":
            return tool_query_slots(db, **args)
        if name == "check_booking_conflict":
            return tool_check_conflict(db, **args)
        if name == "create_booking":
            return tool_create_booking(db, user_id=user_id, **args)
    except TypeError as e:
        return {"ok": False, "error": f"参数错误：{e}"}
    return {"ok": False, "error": f"未知工具：{name}"}
