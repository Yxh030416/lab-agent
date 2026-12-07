"""实验室相关接口"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.models.lab import Lab
from app.models.device import Device

router = APIRouter(prefix="/lab", tags=["实验室"])


@router.get("/list")
def list_labs(keyword: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """实验室列表，支持关键词筛选"""
    q = db.query(Lab).filter(Lab.status == 1)
    if keyword:
        q = q.filter(
            (Lab.name.contains(keyword)) | (Lab.tags.contains(keyword)) | (Lab.description.contains(keyword))
        )
    labs = q.all()

    dev_counts = {}
    for d in db.query(Device).filter(Device.status == 1).all():
        dev_counts[d.lab_id] = dev_counts.get(d.lab_id, 0) + 1

    return {
        "code": 200,
        "message": "操作成功",
        "data": [
            {
                "id": lab.id,
                "name": lab.name,
                "building": lab.building,
                "room": lab.room,
                "capacity": lab.capacity,
                "description": lab.description or "",
                "tags": [t for t in (lab.tags or "").split(",") if t],
                "device_count": dev_counts.get(lab.id, 0),
            }
            for lab in labs
        ],
    }


@router.get("/{lab_id}/devices")
def list_devices(lab_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """某个实验室的设备列表"""
    devices = db.query(Device).filter(Device.lab_id == lab_id).all()
    return {
        "code": 200,
        "message": "操作成功",
        "data": [
            {
                "id": d.id,
                "name": d.name,
                "model": d.model or "",
                "need_training": bool(d.need_training),
                "status": d.status,
            }
            for d in devices
        ],
    }
