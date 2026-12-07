from sqlalchemy.orm import sessionmaker, DeclarativeBase, Mapped, mapped_column
from sqlalchemy import create_engine, DateTime
from app.config import settings
from datetime import datetime
#连上数据库
engine = create_engine(settings.DATABASE_URL)

# 数据库session会话的连接工厂 会话绑定上面的数据库引擎  关闭自动刷新,避免意外提交
SessionLocal = sessionmaker(bind=engine, autoflush=False)
#提供给接口用：每次请求自动拿到数据库连接，用完自动关掉
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
#统一模板：所有数据表自动带上 3 个通用字段
class Base(DeclarativeBase):
    id: Mapped[int] = mapped_column(
        primary_key=True, autoincrement=True, comment="主键ID", sort_order=-1
    )
    create_time: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, comment="创建时间", sort_order=1
    )
    update_time: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间", sort_order=2
    )