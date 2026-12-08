# 系统标准库
import os
import uuid
import struct

from app.settings import IMAGE_STORE_DIR


def save_image_file(bmp_bytes: bytes) -> str:
    """把完整 BMP 字节落盘到 IMAGE_STORE_DIR，返回文件名（不含目录）。"""
    os.makedirs(IMAGE_STORE_DIR, exist_ok=True)
    filename = uuid.uuid4().hex + '.bmp'
    with open(os.path.join(IMAGE_STORE_DIR, filename), 'wb') as f:
        f.write(bmp_bytes)
    return filename


def delete_image_file(filename: str) -> None:
    """删除单张图像文件，不存在则忽略。"""
    if not filename:
        return
    try:
        os.remove(os.path.join(IMAGE_STORE_DIR, filename))
    except FileNotFoundError:
        pass
    except Exception:
        pass


def clear_all_image_files() -> None:
    """清空图像目录下所有 .bmp 文件（清空历史记录时调用）。"""
    if not os.path.isdir(IMAGE_STORE_DIR):
        return
    for name in os.listdir(IMAGE_STORE_DIR):
        if name.lower().endswith('.bmp'):
            try:
                os.remove(os.path.join(IMAGE_STORE_DIR, name))
            except Exception:
                pass


def read_image_bytes(filename: str) -> bytes:
    """读取图像文件原始字节（导出 Excel 时使用），不存在返回空字节。"""
    if not filename:
        return b''
    path = os.path.join(IMAGE_STORE_DIR, filename)
    try:
        with open(path, 'rb') as f:
            return f.read()
    except Exception:
        return b''


def add_bmp_headers(pixel_data: bytes) -> bytes:
    """
    为灰度图像数据添加BMP文件头和信息头
    参数：
        pixel_data: 原始像素数据 (96x16 8-bit灰度)
    返回：
        完整的BMP文件字节数据
    """
    # 基本参数
    width = 96
    height = 16
    bpp = 8  # 8位灰度
    image_size = len(pixel_data)  # 96*16=1536

    # 1. 创建调色板（256色灰度）
    palette = bytearray()
    for i in range(256):
        palette.extend((i, i, i, 0))  # BGR + reserved

    # 2. 计算各段大小
    file_header_size = 14
    info_header_size = 40
    palette_size = len(palette)  # 256*4=1024
    pixel_offset = file_header_size + info_header_size + palette_size  # 14+40+1024=1078

    # 3. 构建文件头 (BITMAPFILEHEADER)：类型 + 文件大小 + 保留1 + 保留2 + 像素偏移
    file_header = struct.pack(
        '<2sIHHI',
        b'BM',                  # 文件类型
        file_header_size + info_header_size + palette_size + image_size,  # 总文件大小
        0,                      # 保留字段1
        0,                      # 保留字段2
        pixel_offset,           # 像素数据偏移量（必须指向调色板之后）
    )

    # 4. 构建信息头 (BITMAPINFOHEADER)
    info_header = struct.pack(
        '<IIiHHIIIIII',
        info_header_size,       # 信息头大小
        width,                  # 宽度
        -height,                # 高度(负数表示从上到下存储)
        1,                      # 颜色平面数
        bpp,                    # 每像素位数
        0,                      # 压缩方式(BI_RGB)
        image_size,             # 图像数据大小
        2835,                   # 水平分辨率(72 DPI)
        2835,                   # 垂直分辨率
        256,                    # 使用的颜色数
        256                     # 重要颜色数
    )

    # 5. 组合所有部分
    return file_header + info_header + palette + pixel_data
