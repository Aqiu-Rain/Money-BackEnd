# 导入系统库
import asyncio
import threading
from queue import Empty

# 导入第三方库
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, WebSocketException, Depends
from loguru import logger
from sqlalchemy.orm import Session

# 导入自定义库
from app.extensions import get_ws_manager, get_rdbms, WebSocketManager
from app.cores.serial_ctrl import message_queue, SerialController

# 定义全局变量
router = APIRouter()

total_count = 0

# 定义websocket端点
@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, ws_manager: WebSocketManager = Depends(get_ws_manager), db: Session = Depends(get_rdbms)):
    try:
        logger.info(f"ready to connect websocket: {websocket}")
        # 建立连接（单例管理器会自动替换旧连接）
        await ws_manager.connect(websocket)

        # 清空上次会话残留的数据，避免旧数据在新会话重复推送
        while True:
            try:
                message_queue.get_nowait()
            except Empty:
                break

        # 创建异步任务：接受串口数据并推送给前端 TODO:将该异步任务放置线程中去执行
        asyncio.create_task(send_serial_data(websocket))

        # 处理客户端请求
        await handle_client_request(websocket, db)
    except Exception as e:
        logger.error(f"websocket error: {str(e)}, websocket: {websocket}")
    finally:
        logger.info(f"ready to disconnect websocket: {websocket}")
        # 只关闭自己，避免误关已建立的新连接
        await ws_manager.disconnect(websocket)


# 定义task： 接受串口数据并推送给前端
async def send_serial_data(websocket: WebSocket):
    try:
        logger.debug("entry send serial data")
        global total_count
        while True:
            try:
                message = message_queue.get_nowait()
            except Empty:
                await asyncio.sleep(0.01)
                continue

            # 推送给前端
            await websocket.send_json(message)
            total_count += 1
            logger.info(f"send serial data to front: {total_count}")
    except WebSocketDisconnect as e:
        logger.warning("websocket has disconnected!")
        return
    except WebSocketException as e:
        logger.warning("websocket exception")
        return
    except RuntimeError as e:
        logger.error(f"run time error: {str(e)}")
        return

# 定义task：处理前端请求
async def handle_client_request(websocket: WebSocket, db: Session):
    # 创建串口控制器
    serial_ctrl = SerialController(db)
    recv_thread = None
    try:
        logger.debug("entry handle client request")
        message = ""

        while True:
            # 前端请求格式
            '''
            {
                "cmd": "set serial param",
                "param": {
                    "port": "COM1",
                    "baudrate": 115200,
                    ...
                }
            }
            '''
            cmd = await websocket.receive_json()
            logger.info(f"front request: {cmd}")

            # 处理前端start请求
            if cmd["cmd"] == "start":
                logger.info("handle front request: start")

                # 接收线程仍在运行时忽略重复start，避免启动多个接收线程
                if recv_thread is not None and recv_thread.is_alive():
                    message = {
                        "type": "notification",
                        "data": "serial already started"
                    }
                    await websocket.send_json(message)
                    continue

                serial_ctrl.set_serial_param(cmd["param"])
                if not serial_ctrl.open_connection():
                    message = {
                        "type": "error",
                        "data": "serial connect failed"
                    }
                    logger.warning(message)
                    await websocket.send_json(message)
                    continue
                recv_thread = threading.Thread(target=serial_ctrl.recv_and_save_data, daemon=True)
                recv_thread.start()
                message = {
                    "type": "notification",
                    "data": "serial connect successfully"
                }
                await websocket.send_json(message)
                logger.info("handle front request: start successfully")

            # 处理前端stop请求
            elif cmd["cmd"] == "stop":
                logger.info("handle front request: stop")
                serial_ctrl.close_connection()
                message = {
                    "type": "notification",
                    "data": "serial close successfully"
                }
                await websocket.send_json(message)
                logger.info("handle front request: stop successfully")
            # 处理心跳
            elif cmd["cmd"] == "heart":
                logger.debug("handle front request: heart")
                message = {
                    "type": "heart",
                    "data": "pong"
                }
                await websocket.send_json(message)
                logger.info("handle front request: heart successfully")
            # 异常处理
            else:
                message = {
                    "type": "error",
                    "data": "unknown command"
                }
                logger.warning(message)
                await websocket.send_json(message)
    except WebSocketDisconnect as e:
        logger.info("websocket has disconnected!")
        serial_ctrl.close_connection()
        return
    except WebSocketException as e:
        logger.info("websocket exception")
        serial_ctrl.close_connection()
        return
    except RuntimeError as e:
        serial_ctrl.close_connection()
        logger.error(f"run time error: {str(e)}")
        return
    finally:
        # 任何退出路径都确保串口关闭、接收线程退出
        serial_ctrl.close_connection()
