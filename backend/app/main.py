import asyncio
import contextlib

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.models import User, Lab, Device, Booking  # noqa: F401  导入后 create_all 才会建表
from app.database import Base, engine, SessionLocal
from app.api import api
from app.service import booking_service

Base.metadata.create_all(bind=engine)  # 自动创建数据表

app = FastAPI(title="智能实验室预约系统")

# 允许前端跨域（本地开发用）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api)


async def _release_expired_loop():
    """每 60 秒自动取消超时未审核的预约，释放时段。"""
    while True:
        try:
            db = SessionLocal()
            try:
                booking_service.release_expired(db)
            finally:
                db.close()
        except Exception:
            pass
        await asyncio.sleep(60)


@app.on_event("startup")
async def _startup():
    app.state.release_task = asyncio.create_task(_release_expired_loop())


@app.on_event("shutdown")
async def _shutdown():
    task = getattr(app.state, "release_task", None)
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


@app.get("/")
def root():
    return {"message": "智能实验室预约系统后端运行中", "docs": "/docs"}
