from fastapi import APIRouter
from app.api.auth import router as auth_router
from app.api.user import router as user_router
from app.api.lab import router as lab_router
from app.api.booking import router as booking_router
from app.api.ai import router as ai_router

api = APIRouter(prefix="/api")

api.include_router(auth_router)
api.include_router(user_router)
api.include_router(lab_router)
api.include_router(booking_router)
api.include_router(ai_router)
