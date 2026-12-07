#配置文件

#BaseSettings：专门用来读取**环境变量 /.env 文件

from pydantic_settings import BaseSettings, SettingsConfigDict
# Python 现代路径工具
from pathlib import Path
# 获取当前文件的绝对路径，并获取其父目录的父目录，即后端项目的根路径
BASE_DIR = Path(__file__).resolve().parent.parent  # 后端项目的根路径
#定义配置类Settings，继承BaseSettings
class Settings(BaseSettings):
    DATABASE_URL: str
    JWT_SECRET_KEY: str
    JWT_EXPIRE_HOURS: int = 24
    JWT_ALGORITHM: str = "HS256"

    # ===== 大模型（兼容 OpenAI 接口）=====
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = ""
    LLM_MODEL: str = "deepseek-chat"
    LLM_MAX_TOOL_ROUNDS: int = 4

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
#- 直接实例化一次，**全局单例**
#项目别的地方 from app.config import settings 就可以直接用settings.DATABASE_URL 拿到数据库链接地址，不用重复读取、解析 .env
settings = Settings()
