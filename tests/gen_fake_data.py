"""
往 result 表插入 N 条带图片的随机假数据，用于测试"清除全部数据"功能。
图片为真实 BMP（96x16 灰度，跟真实冠字号码图像同格式），转 base64 存 image_data 字段。

用法（在 .venv 激活状态下）:
    python tests/gen_fake_data.py            # 默认插 20 条（带图）
    python tests/gen_fake_data.py 100         # 插 100 条（带图）
"""
import sys
import os
import io
import base64
import random
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.extensions import SessionLocal, generate_tables
from app.models import Result
from app.services.image.image_saver import add_bmp_headers

CURRENCIES = ['USD', 'EUR', 'CNY', 'JPY', 'GBP']
DENOMS = ['1', '5', '10', '20', '50', '100']
TF_FLAGS = ['T', 'F']


def gen_fake_bmp_base64() -> str:
    """生成一张随机灰度 96x16 BMP 图，返回 base64 字符串（与真实冠字号码图像同格式）。"""
    # 1. 生成 96*16=1536 字节的随机灰度像素
    pixel_data = bytes(random.getrandbits(8) for _ in range(96 * 16))
    # 2. 用项目自带的函数加 BMP 头，拼成完整 BMP
    bmp_bytes = add_bmp_headers(pixel_data)
    # 3. 转 base64（前端用 data:image/bmp;base64, 直接拼）
    return base64.b64encode(bmp_bytes).decode('ascii')


def gen_one(index: int) -> Result:
    base_time = datetime.now() - timedelta(minutes=random.randint(0, 60 * 24 * 7))
    sno = ''.join(random.choices('AB123456789', k=10))
    return Result(
        date=base_time.strftime('%Y%m%d'),
        time=base_time.strftime('%H%M%S'),
        tf_flag=random.choice(TF_FLAGS),
        valuta=random.choice(DENOMS),
        fsn_count=str(random.randint(1, 100)),
        money_flag=random.choice(CURRENCIES),
        ver='1',
        undefine='0',
        char_num='10',
        sno=sno,
        machine_number='TEST-MACHINE-01',
        reserve1='0',
        image_data=gen_fake_bmp_base64(),
        currency_name=random.choice(CURRENCIES),
        calc_time=base_time,
        create_at=base_time,
    )


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    generate_tables()  # 确保表存在

    db = SessionLocal()
    try:
        before = db.query(Result).count()
        for i in range(n):
            db.add(gen_one(i))
        db.commit()
        after = db.query(Result).count()
        # 估算图片占用
        img_size_kb = len(gen_fake_bmp_base64()) * n / 1024
        print(f"插入完成: 之前 {before} 条, 本次新增 {n} 条(带图), 当前共 {after} 条")
        print(f"图片 base64 约占 {img_size_kb:.0f} KB")
    except Exception as e:
        db.rollback()
        print(f"插入失败: {e}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == '__main__':
    main()
