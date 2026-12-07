"""灌入演示数据：实验室、设备、管理员与普通学生账号"""
from datetime import datetime, timedelta

from app.database import SessionLocal, Base, engine
from app.models import User, Lab, Device, Booking
from app.utils.password import hash_password

Base.metadata.create_all(bind=engine)

LABS = [
    dict(name="计算机基础实验室", building="实验楼A", room="A101", capacity=40,
         description="用于程序设计、数据结构、算法基础实验，配备 40 台开发机",
         tags="编程,算法,计算机"),
    dict(name="人工智能实验室", building="实验楼A", room="A302", capacity=24,
         description="机器学习与深度学习实验，配备 GPU 工作站",
         tags="AI,深度学习,GPU"),
    dict(name="计算机网络实验室", building="实验楼B", room="B201", capacity=30,
         description="网络协议分析与组网实验，配备交换路由设备与 Packet Tracer 环境",
         tags="网络,组网,协议"),
    dict(name="嵌入式与单片机实验室", building="实验楼B", room="B305", capacity=20,
         description="单片机、嵌入式系统开发，配备 STM32 / 51 开发板",
         tags="嵌入式,单片机,硬件"),
    dict(name="3D打印与创客实验室", building="创客空间", room="C001", capacity=12,
         description="3D 打印、激光切割、木工创客空间，需培训后使用",
         tags="3D打印,创客,制造"),
    dict(name="多媒体制作实验室", building="实验楼C", room="C210", capacity=16,
         description="视频剪辑、图像处理、数字媒体创作",
         tags="多媒体,视频,图像"),
]

DEVICES = {
    "人工智能实验室": [("GPU 工作站", "RTX 4090 ×2", 1), ("深度学习服务器", "A100", 1)],
    "计算机网络实验室": [("三层交换机", "华为 S5700", 0), ("路由器", "Cisco 2911", 0)],
    "嵌入式与单片机实验室": [("STM32 开发板", "STM32F407", 0), ("示波器", "Tektronix TBS1102", 1)],
    "3D打印与创客实验室": [("3D 打印机", "拓竹 X1C", 1), ("激光切割机", "XTool D1", 1)],
    "多媒体制作实验室": [("非线性编辑机", "Mac Studio", 0)],
}


def seed():
    db = SessionLocal()
    try:
        if db.query(Lab).count() > 0:
            print("已有数据，跳过灌入")
            return

        # ---- 账号
        if db.query(User).filter(User.username == "admin").first() is None:
            db.add(User(username="admin", password=hash_password("123456"), name="赵老师",
                        role="admin", email="admin@example.com"))
        if db.query(User).filter(User.username == "student").first() is None:
            db.add(User(username="student", password=hash_password("123456"), name="于昕卉",
                        role="student", email="student@example.com"))
        db.commit()

        # ---- 实验室 + 设备
        for item in LABS:
            lab = Lab(**item)
            db.add(lab)
            db.flush()
            for name, model, need_train in DEVICES.get(lab.name, []):
                db.add(Device(lab_id=lab.id, name=name, model=model,
                              need_training=need_train, status=1))
        db.commit()

        # ---- 几条预约记录（让审核页有内容）
        student = db.query(User).filter(User.username == "student").first()
        tomorrow = (datetime.now() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        demo = [
            (1, 9, 11, "数据结构课程实验", "APPROVED"),
            (2, 14, 16, "深度学习课程作业", "PENDING"),
            (3, 10, 12, "计算机网络实验", "PENDING"),
        ]
        for lab_id, h1, h2, purpose, status in demo:
            db.add(Booking(
                user_id=student.id, lab_id=lab_id,
                start_time=tomorrow + timedelta(hours=h1),
                end_time=tomorrow + timedelta(hours=h2),
                purpose=purpose, status=status, source="page",
            ))
        db.commit()

        print(f"灌入完成：实验室 {db.query(Lab).count()} 个，设备 {db.query(Device).count()} 台，"
              f"用户 {db.query(User).count()} 个，预约 {db.query(Booking).count()} 条")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
