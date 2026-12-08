# 系统标准库
import struct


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
