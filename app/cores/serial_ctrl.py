# 导入系统库
import base64
import struct
import re
import time
from collections import deque
from datetime import datetime

# 导入第三方库
import serial
from loguru import logger
from sqlalchemy.orm import Session

# 导入自定义库
from app.services.serial.serial_communication import SerialCommunication
from app.services.serial.serial_model import SerialParameters
from app.cores.banknote_model import BanknoteInfo, TImageSNo
from app.services.image.image_saver import add_bmp_headers, save_image_file
from app.models import Result

# 定义全局变量
# 线程间队列：串口接收线程生产，websocket推送协程消费。
# 有界 deque：满了自动丢最旧，实时页只看最新若干条，绝不让队列无限堆积撑爆内存。
# maxlen 设大：压力测试时入库快、前端消费慢，太小会导致入库了但前端没收到
message_queue = deque(maxlen=1000)

# 定义常量（帧结构：包头4 + 长度2 + 模式标志2 + 纸币信息1644 + 结束标志4）
HEADER = b'\xAE\xAE\xAE\xAE'
END_FLAG = b'\xBE\xBE\xBE\xBE'
MSG_LENGTH = 1650
FRAME_LENGTH = 4 + 2 + MSG_LENGTH

# 批量入库参数：攒满 BATCH_SIZE 条或距上次提交超过 BATCH_INTERVAL 秒就 commit，
# 避免每条一次 fsync（默认 synchronous 下机械硬盘 ~50 次/秒，容易跟不上写入速率）。
BATCH_SIZE = 50
BATCH_INTERVAL = 0.5

recv_data_count = 0
push_data_count = 0
save_data_count = 0


# 定义串口控制器类
class SerialController:
    '''
    功能：
        1. 设置串口参数
        2. 打开/关闭串口（可随时停止接收线程）
        3. 接收数据：缓冲+滑动帧同步，拆包/粘包/噪声均不会导致丢帧或错位
        4. 先入库再推送，入库失败回滚，避免后续记录连续失败
    '''
    def __init__(self, db: Session, data_source: str = 'real'):
        self.db = db
        self.serial_communication = SerialCommunication()
        self.data_source = data_source  # real代表真实数据，test代表从文件读取的测试数据
        self.money_info = None
        self.message = {}
        self._running = False
        self._buffer = bytearray()
        # 批量入库状态
        self._pending = 0
        self._last_commit_ts = time.monotonic()
        # 暂存当前帧的 BMP 原始字节，供 save_data 落盘
        self._bmp_bytes = b''

    # 设置串口参数
    def set_serial_param(self, serial_param: dict):
        self.serial_communication.set_serial_parm(SerialParameters(**serial_param))

    # 打开串口
    def open_connection(self) -> bool:
        logger.debug("open connection")
        # 已连接时视为成功，避免重复start被误报为连接失败
        if self.serial_communication.is_connected():
            return True
        return self.serial_communication.open_connection()

    # 关闭串口
    def close_connection(self):
        # 先清除运行标志，接收线程在下一次读超时后退出
        self._running = False
        if self.serial_communication.is_connected():
            self.serial_communication.close_connection()

    # 数据接收及入库
    def recv_and_save_data(self):
        logger.info("start recv and save data")
        self._running = True
        self._buffer.clear()
        try:
            while self._running:
                # 有数据立即返回，无数据按配置超时等待，保证循环可退出
                chunk = self.serial_communication.read_chunk()
                if chunk:
                    self._buffer.extend(chunk)

                for body in self._extract_frames():
                    self._handle_frame(body)
        except serial.SerialException as e:
            # 主动stop会关闭串口引发异常，属于正常退出，不再推送错误
            if self._running:
                msg = f"serial read failed: {str(e)}"
                logger.error(msg)
                self.push_error(msg, "error")
        except Exception as e:
            msg = f"recv data failed: {str(e)}"
            logger.error(msg)
            self.push_error(msg, "error")
        finally:
            self._running = False
            # 停收时把最后未满一批的记录落盘，避免丢失尾部数据
            self._flush()
            if self.serial_communication.is_connected():
                self.serial_communication.close_connection()
            logger.info("recv and save data stopped")

    # 从缓冲区提取完整帧体（生成器）
    def _extract_frames(self):
        '''滑动查找包头，校验失败仅跳过一个字节重新对齐。
        拆包时等待后续数据，粘包时逐帧提取，绝不清空缓冲区，因此不会丢帧。'''
        while True:
            idx = self._buffer.find(HEADER)
            if idx < 0:
                # 没有完整包头：仅保留末尾可能属于半个包头的3字节，其余为噪声
                if len(self._buffer) > 3:
                    del self._buffer[:-3]
                return

            if idx > 0:
                # 丢弃包头前的噪声字节
                logger.debug(f"skip {idx} noise bytes before header")
                del self._buffer[:idx]

            if len(self._buffer) < FRAME_LENGTH:
                # 帧不完整，等待后续数据
                return

            msg_length = struct.unpack('<H', self._buffer[4:6])[0]
            frame = bytes(self._buffer[:FRAME_LENGTH])
            if msg_length != MSG_LENGTH or frame[-4:] != END_FLAG:
                # 假包头或帧损坏：跳过一个字节重新同步，后续数据全部保留
                logger.warning(f"invalid frame(length={msg_length}), resync")
                del self._buffer[0]
                continue

            del self._buffer[:FRAME_LENGTH]
            yield frame[6:]

    # 处理一个完整帧体：解析 -> 构造消息 -> 入库 -> 推送
    def _handle_frame(self, body: bytes):
        global recv_data_count, push_data_count, save_data_count

        if not self.parse_money_data(body):
            return
        recv_data_count += 1
        logger.info(f"recv data count: {recv_data_count}")

        if not self.push_data():
            return

        # 先入库再推送，避免出现"界面有记录、历史查不到"
        if not self.save_data():
            return
        save_data_count += 1
        logger.info(f"save data count: {save_data_count}")
        try:
            message_queue.append(self.message)
            push_data_count += 1
            logger.info(f"push data count: {push_data_count}")
        except Exception as e:
            logger.error(f"push data failed: {str(e)}")

    # 解析纸币数据（body=模式标志2+纸币信息1644+结束标志4）
    def parse_money_data(self, body: bytes) -> bool:
        try:
            mode_flag = struct.unpack('<H', body[:2])[0]
            if mode_flag != 0x0001:
                logger.warning(f"mode flag is not correct: {mode_flag}")
                return False

            money_data = body[2:-4]
            fmt = '<HHHIH4HHHH12H24HH4H1536s'  # 总长度1644
            fields = struct.unpack(fmt, money_data)
            self.money_info = BanknoteInfo(
                date=fields[0],
                time=fields[1],
                tf_flag=fields[2],
                valuta=fields[3],
                fsn_count=fields[4],
                money_flag=list(fields[5:9]),
                ver=fields[9],
                undefine=fields[10],
                char_num=fields[11],
                sno=list(fields[12:24]),
                machine_number=list(fields[24:48]),
                reserve1=fields[48],
                image_sno=TImageSNo(
                    undefine=list(fields[49:53]),
                    sno=fields[53]
                )
            )
            return True
        except (struct.error, ValueError) as e:
            # 单帧解析失败只丢弃该帧，不影响后续接收
            logger.error(f"parse money data failed: {str(e)}")
            return False

    # 构造推送消息
    def push_data(self) -> bool:
        try:
            # 只保留字母和数字，其余字符用空格代替
            sno_temp = ''.join(chr(c) for c in self.money_info.sno)
            sno_temp = re.sub(r'[^a-zA-Z0-9]', ' ', sno_temp)
            # 原始像素补BMP头：一份落盘存文件，一份base64随WS推给实时页（本地WS，量小可接受）
            self._bmp_bytes = add_bmp_headers(self.money_info.image_sno.sno)
            image_b64 = base64.b64encode(self._bmp_bytes).decode()

            self.message = {
                "type": "serial_data",
                "data": {
                    'date': f"{self.money_info.parsed_date}",
                    'time': f"{self.money_info.parsed_time}",
                    "tf_flag": f"{self.money_info.tf_flag}",
                    'valuta': f"{self.money_info.valuta}",
                    "fsn_count": f"{self.money_info.fsn_count}",
                    'money_flag': self.money_info.currency_code,
                    "ver": f"{self.money_info.ver}",
                    "undefine": f"{self.money_info.undefine}",
                    "char_num": f"{self.money_info.char_num}",
                    "sno": sno_temp,
                    "machine_number": ''.join(chr(c) for c in self.money_info.machine_number),
                    "reserve1": f"{self.money_info.reserve1}",
                    'image_data': image_b64,
                    'currency_name': self.money_info.parsed_currency,
                    'create_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }
            }
            return True
        except Exception as e:
            logger.error(f"build message failed: {str(e)}")
            return False

    # 数据入库（图像落盘，数据库只存文件名；批量 commit）
    def save_data(self) -> bool:
        try:
            # 图像写文件，失败不阻塞主流程（image_path 留空，历史页该条无图）
            image_path = None
            try:
                image_path = save_image_file(self._bmp_bytes)
            except Exception as e:
                logger.error(f"save image file failed: {str(e)}")

            item_data = Result(
                date=self.message['data']['date'],
                time=self.message['data']['time'],
                tf_flag=self.message['data']["tf_flag"],
                valuta=self.message['data']['valuta'],
                fsn_count=self.message['data']["fsn_count"],
                money_flag=self.message['data']['money_flag'],
                ver=self.message['data']["ver"],
                undefine=self.message['data']["undefine"],
                char_num=self.message['data']["char_num"],
                sno=self.message['data']["sno"],
                machine_number=self.message['data']["machine_number"],
                reserve1=self.message['data']["reserve1"],
                image_data=None,
                image_path=image_path,
                currency_name=self.message['data']['currency_name'],
            )
            self.db.add(item_data)
            self._pending += 1
            # 攒满一批或距上次提交超时，则落盘
            if self._pending >= BATCH_SIZE or (time.monotonic() - self._last_commit_ts) >= BATCH_INTERVAL:
                self._flush()
            return True
        except Exception as e:
            # 必须回滚：否则Session进入pending-rollback状态，后续所有记录都会入库失败
            try:
                self.db.rollback()
            except Exception:
                pass
            self._pending = 0
            error_msg = f"save data failed: {str(e)}"
            logger.error(error_msg)
            self.push_error(error_msg)
            return False

    # 提交当前批次（仅由接收线程调用，避免跨线程操作同一 Session）
    def _flush(self) -> bool:
        if self._pending <= 0:
            return True
        try:
            self.db.commit()
            logger.info(f"batch commit ok, {self._pending} records saved")
            self._pending = 0
            self._last_commit_ts = time.monotonic()
            return True
        except Exception as e:
            try:
                self.db.rollback()
            except Exception:
                pass
            self._pending = 0
            logger.error(f"batch commit failed: {str(e)}")
            self.push_error(f"batch commit failed: {str(e)}")
            return False

    # 推送错误提示信息
    def push_error(self, msg: str, type: str = "warning"):
        try:
            message_queue.put_nowait({"type": type, "data": msg})
            return True
        except Exception as e:
            logger.error(f"push error failed: {str(e)}")
            return False
