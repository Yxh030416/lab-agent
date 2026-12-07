"""
工具定义（Function Calling）
============================
原则：
1. 只读工具（查询/推荐）可以直接调用
2. 写操工具（创建预约）必须经过用户确认 —— 见 create_booking 的 requires_confirmation
3. 每个工具返回结构统一，模型能稳定解析

这些函数是「业务层的薄封装」：真正的业务规则在 service 层，保证 AI 入口和人工页面结果一致。
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.service import lab_service, booking_service


# ---------------------------------------------------------------- JSON Schema
TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_labs",
            "description": "列出全部实验室及其基本能力（可做的实验类型、容纳人数、所属楼栋）。用户没说清楚要什么实验室时，可先调用它。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "可选：按名称或实验类型模糊筛选，例如“化学”“3D打印”"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_available_slots",
            "description": "查询某天（或某时间段）内可预约的空闲时段。是实时数据，必须查数据库，不要靠知识库回答。",
            "parameters": {
                "type": "object",
                "properties": {
                    "day": {"type": "string", "description": "日期，格式 YYYY-MM-DD；用户说“明天”时请换算成具体日期"},
                    "start_time": {"type": "string", "description": "可选：开始时间 HH:MM"},
                    "end_time": {"type": "string", "description": "可选：结束时间 HH:MM"},
                    "lab_id": {"type": "integer", "description": "可选：限定某个实验室"},
                    "capacity": {"type": "integer", "description": "可选：最低容纳人数"},
                },
                "required": ["day"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_conflict",
            "description": "校验某个具体时段是否真的可约（冲突检测）。在向用户承诺之前调用，避免推荐了却被拒。",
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
            "description": (
                "创建预约（写操作）。只有在用户明确确认了「实验室 + 日期 + 时段」之后才能调用；"
                "调用前必须向用户复述一遍并等待确认。"
            ),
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

# 需要用户确认的写操作
WRITE_TOOLS = {"create_booking"}


# ---------------------------------------------------------------- 实现
def _parse_dt(day: str, hhmm: str) -> datetime:
    return datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M")


def tool_list_labs(db: Session, keyword: Optional[str] = None) -> Dict[str, Any]:
    labs = lab_service.list_labs(db, keyword=keyword)
    return {
        "ok": True,
        "count": len(labs),
        "data": [
            {
                "lab_id": lab.id,
                "name": lab.name,
                "building": getattr(lab, "building", ""),
                "capacity": getattr(lab, "capacity", None),
                "tags": getattr(lab, "tags", ""),
            }
            for lab in labs
        ],
    }


def tool_query_available_slots(
    db: Session,
    day: str,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    lab_id: Optional[int] = None,
    capacity: Optional[int] = None,
) -> Dict[str, Any]:
    try:
        target_day = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        return {"ok": False, "error": "日期格式应为 YYYY-MM-DD"}

    slots = booking_service.find_available_slots(
        db,
        day=target_day,
        start_time=start_time,
        end_time=end_time,
        lab_id=lab_id,
        min_capacity=capacity,
    )
    return {"ok": True, "day": day, "count": len(slots), "data": slots}


def tool_check_conflict(
    db: Session, lab_id: int, day: str, start_time: str, end_time: str
) -> Dict[str, Any]:
    try:
        start = _parse_dt(day, start_time)
        end = _parse_dt(day, end_time)
    except ValueError:
        return {"ok": False, "error": "日期或时间格式不正确"}

    if end <= start:
        return {"ok": False, "error": "结束时间必须晚于开始时间"}

    conflict = booking_service.check_conflict(db, lab_id=lab_id, start=start, end=end)
    if conflict:
        return {"ok": True, "available": False, "reason": conflict}
    return {"ok": True, "available": True}


def tool_create_booking(
    db: Session, user_id: int, lab_id: int, day: str, start_time: str, end_time: str, purpose: str
) -> Dict[str, Any]:
    # 兜底：即使模型跳过了确认，业务层也会再校验一次
    try:
        start = _parse_dt(day, start_time)
        end = _parse_dt(day, end_time)
    except ValueError:
        return {"ok": False, "error": "日期或时间格式不正确"}

    # 规则校验：时长 / 开放时间 / 提前量，均来自知识库中同一套规则
    err = booking_service.validate_rules(start=start, end=end)
    if err:
        return {"ok": False, "error": err}

    conflict = booking_service.check_conflict(db, lab_id=lab_id, start=start, end=end)
    if conflict:
        return {"ok": False, "error": conflict}

    booking = booking_service.create_booking(
        db, user_id=user_id, lab_id=lab_id, start=start, end=end, purpose=purpose
    )
    return {
        "ok": True,
        "booking_id": booking.id,
        "status": booking.status,
        "message": f"已提交预约申请（编号 {booking.id}），等待管理员审核。",
    }


def dispatch(name: str, args: Dict[str, Any], db: Session, user_id: int) -> Dict[str, Any]:
    """把模型的工具调用路由到具体实现。"""
    if name == "list_labs":
        return tool_list_labs(db, **args)
    if name == "query_available_slots":
        return tool_query_available_slots(db, **args)
    if name == "check_conflict":
        return tool_check_conflict(db, **args)
    if name == "create_booking":
        return tool_create_booking(db, user_id=user_id, **args)
    return {"ok": False, "error": f"未知工具：{name}"}
