"""
虚拟串口发帧脚本：模拟点钞机往后端发数据，用于测试"帧错位恢复"功能。

com0com 虚拟串口对: COM4 (后端连) <-> COM5 (脚本发)

用法（在 .venv 激活状态下）:
    # 正常发 10 帧（不乱字节）
    python tests/send_fake_frame.py COM5 10

    # 发 10 帧，每 3 帧后故意丢 2 字节（模拟串口不稳定）
    python tests/send_fake_frame.py COM5 10 --corrupt-every 3 --corrupt-bytes 2

参数说明:
    port          : 虚拟串口名（COM5，后端连 COM4）
    count         : 发多少帧
    --baudrate    : 波特率，默认 384000（跟后端设置一致）
    --corrupt-every : 每隔 N 帧制造一次错位（0=不制造）
    --corrupt-bytes : 错位时丢几个字节
"""
import sys
import os
import struct
import random
import time
import argparse

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import serial

# 协议常量（跟后端 serial_ctrl.py 保持一致）
HEADER = b'\xAE\xAE\xAE\xAE'
END_FLAG = b'\xBE\xBE\xBE\xBE'
MSG_LENGTH = 1650  # 2 + 1644 + 4


def encode_date(y: int, m: int, d: int) -> int:
    """按协议公式编码日期: Date = ((Year-1980)<<9) + (Month<<5) + Day"""
    return ((y - 1980) << 9) + (m << 5) + d


def encode_time(h: int, mi: int, s: int) -> int:
    """按协议公式编码时间: Time = (Hour<<11) + (Minute<<5) + Second//2"""
    return (h << 11) + (mi << 5) + (s // 2)


def build_one_frame(sno_seed: int = 0) -> bytes:
    """构造一条完整的 1650 字节帧。"""
    # 4 个合法币种代码的 ASCII（每个 UInt16 = 一个大写字母，跟后端 currency_code 解析一致）
    currency_ascii = [ord(c) for c in 'USD\0']  # U=85, S=83, D=68, 0
    # 冠字号码 12 个字符（A-Z + 数字）
    sno_str = f'A{sno_seed:011d}'[:12].ljust(12, '0')
    sno_ascii = [ord(c) for c in sno_str]
    # 机具编号 24 个字符
    machine_str = f'TEST-M-{sno_seed:014d}'[:24].ljust(24, '0')
    machine_ascii = [ord(c) for c in machine_str]
    # 合法日期时间（按协议公式编码，避免后端解析报错）
    date_encoded = encode_date(2025, random.randint(1, 12), random.randint(1, 28))
    time_encoded = encode_time(random.randint(0, 23), random.randint(0, 59), random.randint(0, 59))

    # 纸币信息格式（跟 serial_ctrl.py 的 fmt 完全一致）
    # '<HHHIH4HHHH12H24HH4H1536s' 总长度=1644
    money_info = struct.pack(
        '<HHHIH4HHHH12H24HH4H1536s',
        date_encoded,                    # date (合法编码)
        time_encoded,                    # time (合法编码)
        random.choice([0, 1]),           # tf_flag (真假)
        random.choice([1, 5, 10, 20, 50, 100]),  # valuta
        random.randint(1, 100),          # fsn_count
        # money_flag[4] - 必须是合法 ASCII 大写字母
        currency_ascii[0], currency_ascii[1], currency_ascii[2], currency_ascii[3],
        1,                               # ver
        0,                               # undefine
        10,                              # char_num
        # sno[12] - 冠字号码
        *sno_ascii,
        # machine_number[24]
        *machine_ascii,
        0,                               # reserve1
        # TImageSNo: undefine[4] + sno(1536 bytes)
        0, 0, 0, 0,
        bytes(random.getrandbits(8) for _ in range(1536)),  # 图像像素
    )

    # 拼完整帧: 包头(4) + 长度(2) + 模式(2) + 纸币信息(1644) + 包尾(4)
    frame = HEADER + struct.pack('<H', MSG_LENGTH) + struct.pack('<H', 0x0001) + money_info + END_FLAG
    assert len(frame) == MSG_LENGTH + 6, f"frame length wrong: {len(frame)}"
    return frame


def main():
    parser = argparse.ArgumentParser(description='发模拟点钞帧到虚拟串口')
    parser.add_argument('port', help='串口名，如 COM5（后端连 COM4）')
    parser.add_argument('count', type=int, default=10, help='发多少帧')
    parser.add_argument('--baudrate', type=int, default=384000)
    parser.add_argument('--corrupt-every', type=int, default=0, help='每隔N帧制造一次错位(0=不制造)')
    parser.add_argument('--corrupt-bytes', type=int, default=2, help='错位时丢几个字节')
    parser.add_argument('--interval', type=int, default=200, help='每帧发送间隔(毫秒)，压力测试可设0')
    parser.add_argument('--quiet', action='store_true', help='静默模式，只输出汇总')
    args = parser.parse_args()

    ser = serial.Serial(
        port=args.port,
        baudrate=args.baudrate,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=1,
        write_timeout=3,  # write 最多等 3 秒，防止永久阻塞不响应 Ctrl+C
    )

    print(f"已打开 {args.port}, 波特率 {args.baudrate}, 准备发 {args.count} 帧, 间隔 {args.interval}ms", flush=True)

    try:
        for i in range(args.count):
            frame = build_one_frame(i)

            # 决定是否制造错位：在当前帧之前插乱字节（模拟串口字节流错位）
            corrupt = (args.corrupt_every > 0 and (i + 1) % args.corrupt_every == 0)

            if corrupt:
                garbage = bytes([random.randint(0, 255) for _ in range(args.corrupt_bytes)])
                ser.write(garbage)
                ser.flush()
                if not args.quiet:
                    print(f"帧 {i+1}: 先发了 {args.corrupt_bytes} 字节乱码(制造错位)", flush=True)
                time.sleep(0.05)

            ser.write(frame)
            ser.flush()
            if not args.quiet:
                print(f"帧 {i+1}: 已发(正常)", flush=True)
            elif (i + 1) % 100 == 0:
                print(f"已发 {i+1}/{args.count} 帧", flush=True)

            if args.interval > 0:
                time.sleep(args.interval / 1000)

        print(f"\n全部发完，共 {args.count} 帧", flush=True)
    finally:
        ser.close()
        print("串口已关闭")


if __name__ == '__main__':
    main()
