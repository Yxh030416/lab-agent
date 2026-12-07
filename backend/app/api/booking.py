"""预约相关接口"""
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.models.booking import Booking
from app.models.lab import Lab
from app.service import booking_service

router = APIRouter(prefix="/booking", tags=["预约"])

STATUS_TEXT = {
    "PENDING": "待审核",
    "APPROVED": "已通过",
    "REJECTED": "已拒绝",
    "CANCELLED": "已取消",
}


class BookingCreate(BaseModel):
    lab_id: int
    day: str          # YYYY-MM-DD
    start_time: str   # HH:MM
    end_time: str     # HH:MM
    purpose: str = ""


class BookingAction(BaseModel):
    reason: str = ""


@router.get("/slots")
def get_slots(
    day: str,
    lab_id: int | None = None,
    capacity: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """查询某天空闲时段"""
    try:
        target = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        return {"code": 400, "message": "日期格式应为 YYYY-MM-DD"}

    slots = booking_service.find_available_slots(db, day=target, lab_id=lab_id, min_capacity=capacity)
    return {"code": 200, "message": "操作成功", "data": slots}


@router.post("/create")
def create(
    data: BookingCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创建预约（页面入口）"""
    try:
        start = datetime.strptime(f"{data.day} {data.start_time}", "%Y-%m-%d %H:%M")
        end = datetime.strptime(f"{data.day} {data.end_time}", "%Y-%m-%d %H:%M")
    except ValueError:
        return {"code": 400, "message": "日期或时间格式不正确"}

    err = booking_service.validate_rules(start, end)
    if err:
        return {"code": 400, "message": err}

    conflict = booking_service.check_conflict(db, lab_id=data.lab_id, start=start, end=end)
    if conflict:
        return {"code": 400, "message": conflict}

    booking = booking_service.create_booking(
        db, user_id=user.id, lab_id=data.lab_id, start=start, end=end, purpose=data.purpose, source="page"
    )
    return {"code": 200, "message": "提交成功，等待管理员审核", "data": {"id": booking.id}}


@router.get("/my")
def my_bookings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """我的预约"""
    rows = (
        db.query(Booking, Lab)
        .join(Lab, Lab.id == Booking.lab_id)
        .filter(Booking.user_id == user.id)
        .order_by(Booking.start_time.desc())
        .all()
    )
    return {
        "code": 200,
        "message": "操作成功",
        "data": [
            {
                "id": b.id,
                "lab_name": lab.name,
                "building": lab.building,
                "day": b.start_time.strftime("%Y-%m-%d"),
                "start_time": b.start_time.strftime("%H:%M"),
                "end_time": b.end_time.strftime("%H:%M"),
                "purpose": b.purpose,
                "status": b.status,
                "status_text": STATUS_TEXT.get(b.status, b.status),
                "reject_reason": b.reject_reason or "",
                "cancel_reason": b.cancel_reason or "",
                "source": b.source,
            }
            for b, lab in rows
        ],
    }


@router.post("/{booking_id}/cancel")
def cancel(booking_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """取消预约（仅本人、仅待审核/已通过）"""
    b = db.query(Booking).filter(Booking.id == booking_id, Booking.user_id == user.id).first()
    if not b:
        return {"code": 404, "message": "预约不存在"}
    if b.status not in ("PENDING", "APPROVED"):
        return {"code": 400, "message": "当前状态不可取消"}
    b.status = "CANCELLED"
    b.cancel_reason = "用户主动取消"
    db.commit()
    return {"code": 200, "message": "已取消"}


# ---------------------------------------------------------------- 管理员
@router.get("/pending")
def pending_list(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """待审核列表（管理员）"""
    if user.role != "admin":
        return {"code": 403, "message": "仅管理员可操作"}

    rows = (
        db.query(Booking, Lab, User)
        .join(Lab, Lab.id == Booking.lab_id)
        .join(User, User.id == Booking.user_id)
        .filter(Booking.status == "PENDING")
        .order_by(Booking.start_time.asc())
        .all()
    )
    return {
        "code": 200,
        "message": "操作成功",
        "data": [
            {
                "id": b.id,
                "applicant": u.name,
                "lab_name": lab.name,
                "day": b.start_time.strftime("%Y-%m-%d"),
                "start_time": b.start_time.strftime("%H:%M"),
                "end_time": b.end_time.strftime("%H:%M"),
                "purpose": b.purpose,
                "source": b.source,
            }
            for b, lab, u in rows
        ],
    }


@router.post("/{booking_id}/review")
def review(
    booking_id: int,
    action: str,
    data: BookingAction,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """审核通过 / 拒绝（管理员）"""
    if user.role != "admin":
        return {"code": 403, "message": "仅管理员可操作"}

    b = db.query(Booking).filter(Booking.id == booking_id).first()
    if not b:
        return {"code": 404, "message": "预约不存在"}
    if b.status != "PENDING":
        return {"code": 400, "message": "该申请已处理"}

    if action == "approve":
        b.status = "APPROVED"
    elif action == "reject":
        b.status = "REJECTED"
        b.reject_reason = data.reason or "管理员拒绝"
    else:
        return {"code": 400, "message": "action 只能是 approve 或 reject"}

    db.commit()
    return {"code": 200, "message": "处理成功"}
