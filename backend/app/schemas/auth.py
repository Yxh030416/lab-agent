from pydantic import BaseModel
#自动把 JSON 转成 Python 对象,规范、校验前端传给后端的数据，同时规范后端返回给前端的数据，做一层安全过滤。
class LoginRequest(BaseModel):
    username: str
    password: str