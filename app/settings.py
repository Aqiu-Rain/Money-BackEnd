# 导入系统库
import os
import sys
from typing import List

# 定义全局变量
USER_HOME = os.path.expanduser("~")
STATIC_DIR = os.path.join(os.path.dirname(__file__), 'ui')
DB_STORE_DIR = os.path.join(USER_HOME, 'AppData', 'Roaming', 'GraceTek', 'DB')
LOG_STORE_DIR = os.path.join(USER_HOME, 'AppData', 'Roaming', 'GraceTek', 'Log')
# 冠字号码图像落盘目录：图像不再存入数据库（避免库体积膨胀到 GB 级拖慢所有查询）
IMAGE_STORE_DIR = os.path.join(USER_HOME, 'AppData', 'Roaming', 'GraceTek', 'Images')


# 定义所有配置数据
class Settings:
    class APP:
        APP_TITLE: str = 'Cash Management SW_GRACETEK'
        APP_VERSION: str = '1.0.0'
        APP_DESCRIPTION: str = '[Money] 点钞数据记录.'
        BACKEND_SERVER: str = 'http://127.0.0.1:8000'

        GLOBAL_API_PREFIX: str = ''

    class DB:
        AUTO_FLASH: bool = True
        PREFIX: str = 'sqlite:///' if sys.platform.startswith('win') else 'sqlite:////'
        DATABASE_URL: str = PREFIX + os.path.join(DB_STORE_DIR, 'database.db')

    class CORS_MIDDLEWARE:
        ALLOW_METHODS: List[str] = ["*"]
        ALLOW_HEADERS: List[str] = ["*"]
        # 生产环境前后端同源无需CORS，仅放行前端dev server用于联调，不再使用"*"
        ALLOW_ORIGINS: List[str] = ["http://127.0.0.1:8001", "http://localhost:8001"]
        ALLOW_CREDENTIALS: bool = True

    class LOGGING:
        LEVEL: str = 'INFO'
        FORMAT: str = '{time:YYYY-MM-DD HH:mm:ss} | {level} | {module}:{file}:{function}():{line} -> {message}'
        ENQUEUE: bool = True
        DIAGNOSE: bool = True
        TRACEBACK: bool = True
        LOG_NAME: str = os.path.join(LOG_STORE_DIR, 'log.log')
        RETENTION: int = 5

    class DATA_SOURCE:
        REAL_OR_TEST: str = 'real' # real代表数据是真实数据，test代表数据是从文件中读取的测试数据

def load_app_settings() -> Settings:
    settings = Settings()
    return settings
