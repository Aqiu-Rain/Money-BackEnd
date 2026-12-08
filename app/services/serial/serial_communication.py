# 导入系统库
from loguru import logger

# 导入第三方库
import serial
import serial.tools
import serial.tools.list_ports_windows
# import serial.tools.list_ports_posix

# 导入自定义库
from app.services.serial.serial_model import SerialParameters

# 定义串口通信类
class SerialCommunication:
    def __init__(self):
        """初始化串口通信参数"""
        self.serial_parameters = None  # 串口通信参数
        self.serial_conn = serial.Serial()  # 串口连接对象

    def set_serial_parm(self, serial_param: SerialParameters):
        if serial_param:
            self.serial_parameters = serial_param

    def open_connection(self) -> bool:
        """打开串口连接"""
        logger.debug("open connection")
        try:
            # 设置串口通信参数
            self.serial_conn.port = self.serial_parameters.port
            self.serial_conn.baudrate = self.serial_parameters.baudrate
            self.serial_conn.bytesize = self.serial_parameters.bytesize
            self.serial_conn.parity = self.serial_parameters.parity
            self.serial_conn.stopbits = self.serial_parameters.stopbits
            # 使用配置的超时时间，超时返回空数据，接收线程借此轮询退出，stop才能生效
            self.serial_conn.timeout = self.serial_parameters.timeout or 0.5
            self.serial_conn.xonxoff = self.serial_parameters.xonxoff
            self.serial_conn.rtscts = self.serial_parameters.rtscts
            self.serial_conn.dsrdtr = self.serial_parameters.dsrdtr
            self.serial_conn.rts = False
            self.serial_conn.dtr = False

            # 打开串口连接
            self.serial_conn.open()
            logger.info(f"open serial successfully: {self.serial_parameters.port}")
            return self.serial_conn.is_open

        except serial.SerialException as e:
            logger.error(f"failed to open serial : {self.serial_parameters.port}: {str(e)}")
            return False

    def close_connection(self):
        """关闭串口连接"""
        if self.serial_conn and self.serial_conn.is_open:
            self.serial_conn.close()
            logger.info(f"close connection successfully: {self.serial_parameters.port}")
            self.serial_conn = None

    def send_data(self, data: str) -> bool:
        """发送数据到串口"""
        # 检查串口是否连接
        if not self.serial_conn or not self.serial_conn.is_open:
            logger.warning(f"send data failed: serial don't connect")
            raise serial.SerialException("Serial port not connected")

        # 开始发送数据
        try:
            self.serial_conn.write(data.encode())
            self.serial_conn.flush()  # 等待数据发送完成
            return True
        except serial.SerialTimeoutException:
            logger.warning(f"send data failed: timeout")
            raise
        except serial.SerialException as e:
            logger.error(f"send data failed: {str(e)}")
            raise

    def read_chunk(self, max_size: int = 4096) -> bytes:
        """读取当前可用数据
        有数据时立即返回，无数据时按配置超时阻塞等待，超时返回b''。
        调用方通过超时周期性地检查退出标志，保证stop能及时生效。
        """
        if not self.serial_conn or not self.serial_conn.is_open:
            raise serial.SerialException("serial port not connected")

        waiting = self.serial_conn.in_waiting
        size = min(waiting, max_size) if waiting > 0 else 1
        return self.serial_conn.read(size)

    def is_connected(self) -> bool:
        """检查连接状态"""
        return self.serial_conn and self.serial_conn.is_open


def get_ports():
    port_data = serial.tools.list_ports_windows.comports()
    for port, desc, hwid in sorted(port_data):
        logger.info(f"port:{port}, desc:{desc}, hwid:{hwid}")

    connnected_ports = [{"Port":port, "Desc":desc} for (port, desc, hwid) in sorted(port_data)]
    logger.info(f"connnected ports: {str(connnected_ports)}")
    return connnected_ports
