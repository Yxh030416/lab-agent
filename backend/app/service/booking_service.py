"""
预约业务服务（AI 入口与页面共用同一套逻辑）
==========================================

规则来源：docs/KNOWLEDGE.md
    单次 1–4 小时 / 最多提前 7 天 / 至少提前 2 小时 / 开放 08:00–22:00 / 周日不开放
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.models.booking import Booking
from app.models.lab import Lab

# ---------------------------------------------------------------- 规则常量
MIN_DURATION = timedelta(hours=1)
MAX_DURATION = timedelta(hours=4)
MAX_ADVANCE_DAYS = 7
MIN_ADVANCE = timedelta(hours=2)

OPEN_START = time(8, 0)
OPEN_END = time(22, 0)

OCCUPYING_STATUS = ("PENDING", "APPROVED")


def validate_rules(start: datetime, end: datetime, now: Optional[datetime] = None) -> Optional[str]:
    """按规则校验。通过返回 None，不通过返回原因。"""
    now = now or datetime.now()

    if end <= start:
        return "结束时间必须晚于开始时间"
    if start < now:
        return "不能预约过去的时间"
    if start - now < MIN_ADVANCE:
        return "预约须至少提前 2 小时提交"

    duration = end - start
    if duration < MIN_DURATION:
        return "单次预约最短 1 小时"
    if duration > MAX_DURATION:
        return "单次预约最长 4 小时"

    if start.date() != end.date():
        return "暂不支持跨天预约"

    if start.date() > (now + timedelta(days=MAX_ADVANCE_DAYS)).date():
        return f"最多可提前 {MAX_ADVANCE_DAYS} 天预约"

    if start.time() < OPEN_START or end.time() > OPEN_END:
        return "超出开放时间（08:00–22:00）"

    if start.weekday() == 6:
        return "周日不开放"

    return None


def check_conflict(db: Session, lab_id: int, start: datetime, end: datetime) -> Optional[str]:
    """时段冲突检测：待审核与已通过都视为占用。"""
    conflict = (
        db.query(Booking)
        .filter(
            Booking.lab_id == lab_id,
            Booking.status.in_(OCCUPYING_STATUS),
            and_(Booking.start_time < end, Booking.end_time > start),
        )
        .first()
    )
    if conflict:
        state = {"PENDING": "待审核", "APPROVED": "已通过"}.get(conflict.status, conflict.status)
        return f"该时段已被占用（预约 #{conflict.id}，{state}）"
    return None


def _hits(bookings, start: datetime, end: datetime) -> bool:
    return any(b.start_time < end and b.end_time > start for b in bookings)


def find_available_slots(
    db: Session,
    day: date,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    lab_id: Optional[int] = None,
    min_capacity: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """返回某天可用的 (实验室, 时段) 组合。"""
    q = db.query(Lab).filter(Lab.status == 1)
    if lab_id:
        q = q.filter(Lab.id == lab_id)
    if min_capacity:
        q = q.filter(Lab.capacity >= min_capacity)
    labs = q.all()

    try:
        lo = max(OPEN_START, datetime.strptime(start_time, "%H:%M").time()) if start_time else OPEN_START
        hi = min(OPEN_END, datetime.strptime(end_time, "%H:%M").time()) if end_time else OPEN_END
    except ValueError:
        lo, hi = OPEN_START, OPEN_END

    results: List[Dict[str, Any]] = []
    for lab in labs:
        booked = (
            db.query(Booking)
            .filter(
                Booking.lab_id == lab.id,
                Booking.status.in_(OCCUPYING_STATUS),
                Booking.start_time >= datetime.combine(day, time.min),
                Booking.end_time <= datetime.combine(day, time.max),
            )
            .all()
        )

        cursor = datetime.combine(day, lo)
        limit = datetime.combine(day, hi)
        while cursor + MIN_DURATION <= limit:
            free_end = cursor + MIN_DURATION
            while free_end + MIN_DURATION <= limit and not _hits(booked, cursor, free_end + MIN_DURATION):
                free_end += MIN_DURATION
            if not _hits(booked, cursor, free_end):
                results.append({
                    "lab_id": lab.id,
                    "lab_name": lab.name,
                    "building": lab.building,
                    "capacity": lab.capacity,
                    "day": day.isoformat(),
                    "start_time": cursor.strftime("%H:%M"),
                    "end_time": free_end.strftime("%H:%M"),
                })
            cursor = free_end

    return results[:30]


def create_booking(
    db: Session,
    user_id: int,
    lab_id: int,
    start: datetime,
    end: datetime,
    purpose: str,
    source: str = "page",
) -> Booking:
    booking = Booking(
        user_id=user_id,
        lab_id=lab_id,
        start_time=start,
        end_time=end,
        purpose=purpose,
        status="PENDING",
        source=source,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return booking


def release_expired(db: Session, timeout_hours: int = 24) -> int:
    """取消超时未审核的申请并释放时段。"""
    deadline = datetime.now() - timedelta(hours=timeout_hours)
    expired = db.query(Booking).filter(Booking.status == "PENDING", Booking.create_time < deadline).all()
    for b in expired:
        b.status = "CANCELLED"
        b.cancel_reason = "超时未审核自动释放"
    if expired:
        db.commit()
    return len(expired)
