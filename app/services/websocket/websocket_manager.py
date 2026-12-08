# 导入系统库
from loguru import logger

# 导入第三方库
from fastapi import WebSocket

# 导入自定义库

# 定义全局变量

# 定义websocket管理器
class WebSocketManager:
    def __init__(self):
        self.active_connection: WebSocket = None

    # 添加连接（新连接会替换旧连接，保证全局只有一个消费方，避免队列被多个连接抢数据）
    async def connect(self, websocket: WebSocket):
        if self.active_connection:
            await self.disconnect()
        await websocket.accept()
        self.active_connection = websocket
        logger.info(f"connect websocket sucessfully : {websocket}")

    # 移除连接
    async def disconnect(self, websocket: WebSocket = None):
        # 旧连接退出清理时，若当前已是新连接，则不误关新连接
        if websocket is not None and self.active_connection is not websocket:
            return
        try:
            if self.active_connection:
                await self.active_connection.close()
                self.active_connection = None
                logger.info("disconnect websocket successfully")
        except RuntimeError as e:
            logger.error(f"disconnect websocket failed: {str(e)}")
            self.active_connection = None
