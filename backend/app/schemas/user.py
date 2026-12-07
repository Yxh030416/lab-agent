from pydantic import BaseModel, ConfigDict
#**返回给前端用的 Schema（响应模型）**。
#专门规定：后端查完数据库的用户信息之后，**发给前端的 JSON 里面包含哪些字段、是什么类型**。
class UserResponse(BaseModel):
    id: int
    username: str
    name: str
    role: str
    phone: str | None = None
    email: str | None = None
    status: int
#自动把python对象的属性值转换成 JSON 返回给前端，**并且可以直接从 ORM 模型对象里读取数据**。
    model_config = ConfigDict(from_attributes=True)