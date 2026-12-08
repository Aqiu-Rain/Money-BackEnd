"""临时脚本：向数据库写入 200 条测试点钞记录，用于功能测试。

图像按正式格式落盘到 IMAGE_STORE_DIR，数据库只存 image_path。
"""
import random
from datetime import datetime, timedelta

from app import create_app
from app.extensions import SessionLocal
from app.models import Result
from app.services.image.image_saver import add_bmp_headers, save_image_file

COUNT = 200
MACHINE_NUMBER = "GRACETEK-M001"
CURRENCY = {
    "USD": ("美元", [100, 50, 20, 10, 5, 1]),
    "CNY": ("人民币", [100, 50, 20, 10, 5, 1]),
    "EUR": ("欧元", [200, 100, 50, 20, 10, 5]),
    "GBP": ("英镑", [50, 20, 10, 5]),
    "JPY": ("日元", [10000, 5000, 2000, 1000]),
}


def make_sno() -> str:
    """生成 10 位冠字号码（字母 + 数字）"""
    return "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789", k=10))


def make_image_file() -> str:
    """96x16 灰度图补 BMP 头后落盘，返回文件名（数据库只存文件名）"""
    pixels = bytes(random.getrandbits(8) for _ in range(96 * 16))
    return save_image_file(add_bmp_headers(pixels))


def main():
    random.seed(42)
    create_app()  # 建表 / 补列 / 建目录

    db = SessionLocal()
    try:
        start = datetime.now() - timedelta(days=30)
        span = int((datetime.now() - start).total_seconds())
        # 时间递增分布，便于按时间范围搜索
        stamps = sorted(start + timedelta(seconds=random.randint(0, span)) for _ in range(COUNT))

        for ts in stamps:
            code = random.choice(list(CURRENCY))
            name, denominations = CURRENCY[code]
            sno = make_sno()
            db.add(Result(
                date=ts.strftime("%Y-%m-%d"),
                time=str((ts.hour, ts.minute, ts.second)),
                tf_flag=random.choices(["1", "0"], weights=[9, 1])[0],
                valuta=str(random.choice(denominations)),
                fsn_count=str(random.randint(1, 100)),
                money_flag=code,
                ver=random.choice(["1", "2"]),
                undefine="0",
                char_num=str(len(sno)),
                sno=sno,
                machine_number=MACHINE_NUMBER,
                reserve1="0",
                image_data=None,
                image_path=make_image_file(),
                currency_name=name,
                calc_time=ts,
                create_at=ts,
            ))
        db.commit()
        print(f"已写入 {COUNT} 条测试数据")
        print(f"当前记录总数: {db.query(Result).count()}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
