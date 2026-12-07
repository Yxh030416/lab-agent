"""设备 ORM 模型"""
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Integer
from app.database import Base


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = {"comment": "设备信息表"}

    lab_id: Mapped[int] = mapped_column(Integer, comment="所属实验室ID", index=True)
    name: Mapped[str] = mapped_column(String(100), comment="设备名称", nullable=False)
    model: Mapped[str | None] = mapped_column(String(100), comment="型号")
    need_training: Mapped[int] = mapped_column(Integer, comment="是否需要培训：1-需要，0-不需要", default=0)
    status: Mapped[int] = mapped_column(Integer, comment="状态：1-可用，0-维修中", default=1)
