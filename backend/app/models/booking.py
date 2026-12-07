"""
预约 ORM 模型

状态机：
    PENDING(待审核) → APPROVED(已通过) / REJECTED(已拒绝) / CANCELLED(已取消)

占用规则：PENDING 与 APPROVED 都视为占用时段，
避免「待审核的时段被人重复约掉」和「过期申请长期占死」。
"""
from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Integer, DateTime
from app.database import Base


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = {"comment": "预约记录表"}

    user_id: Mapped[int] = mapped_column(Integer, comment="申请人ID", index=True)
    lab_id: Mapped[int] = mapped_column(Integer, comment="实验室ID", index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime, comment="开始时间", index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime, comment="结束时间")
    purpose: Mapped[str] = mapped_column(String(200), comment="用途说明", default="")
    status: Mapped[str] = mapped_column(
        String(20), comment="状态：PENDING/APPROVED/REJECTED/CANCELLED", default="PENDING", index=True
    )
    reject_reason: Mapped[str | None] = mapped_column(String(200), comment="拒绝原因")
    cancel_reason: Mapped[str | None] = mapped_column(String(200), comment="取消原因")
    source: Mapped[str] = mapped_column(String(20), comment="来源：page-页面，ai-AI助手", default="page")
