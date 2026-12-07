"""实验室 ORM 模型"""
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Integer, Text
from app.database import Base


class Lab(Base):
    __tablename__ = "labs"
    __table_args__ = {"comment": "实验室信息表"}

    name: Mapped[str] = mapped_column(String(100), comment="实验室名称", nullable=False)
    building: Mapped[str] = mapped_column(String(50), comment="所属楼栋", default="")
    room: Mapped[str] = mapped_column(String(50), comment="房间号", default="")
    capacity: Mapped[int] = mapped_column(Integer, comment="容纳人数", default=20)
    description: Mapped[str | None] = mapped_column(Text, comment="实验室简介 / 可做的实验")
    tags: Mapped[str] = mapped_column(String(200), comment="标签，逗号分隔", default="")
    status: Mapped[int] = mapped_column(Integer, comment="状态：1-开放，0-关闭", default=1)
