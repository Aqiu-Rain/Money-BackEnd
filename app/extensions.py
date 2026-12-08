# 导入系统库

# 导入第三方库
from loguru import logger
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import declarative_base, sessionmaker

# 导入自定义库
from app.services.websocket.websocket_manager import WebSocketManager
from app.settings import load_app_settings

# 定义全局变量
config = load_app_settings()

# SQLite 优化：
# 1. check_same_thread=False：接收线程与请求线程共享连接池所需
# 2. 每个连接开启 WAL 日志 + synchronous=NORMAL，写入吞吐提升数倍且读写不互锁
# 3. temp_store=MEMORY 避免临时表落盘；cache_size 给足页缓存（单位：KB，负值表示 KB）
connect_args = {}
if config.DB.DATABASE_URL.startswith('sqlite'):
    connect_args = {'check_same_thread': False}

engine = create_engine(config.DB.DATABASE_URL, connect_args=connect_args)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    if config.DB.DATABASE_URL.startswith('sqlite'):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute('PRAGMA journal_mode=WAL')
            cursor.execute('PRAGMA synchronous=NORMAL')
            cursor.execute('PRAGMA temp_store=MEMORY')
            cursor.execute('PRAGMA cache_size=-65536')  # 64MB 页缓存
        finally:
            cursor.close()


SessionLocal = sessionmaker(autoflush=config.DB.AUTO_FLASH, bind=engine)
Base = declarative_base()

# websocket manager单例：所有连接共享，确保同时只有一个活跃连接
_ws_manager = WebSocketManager()

# 获取websocket manager实例
def get_ws_manager():
    return _ws_manager
        


def get_rdbms():
    rdbms = SessionLocal()
    try:
        yield rdbms
    finally:
        rdbms.close()


def get_rdbms_sync():
    rdbms = SessionLocal()
    return rdbms


def generate_tables():
    Base.metadata.create_all(bind=engine)