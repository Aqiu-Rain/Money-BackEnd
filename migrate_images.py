"""一次性迁移：把库内 image_data(base64) 转为落盘文件，回填 image_path 并清空 image_data。

幂等：image_path 已非空的行会跳过。可重复运行，不会重复生成文件。
用法（在 Money-BackEnd 目录下）：
    python migrate_images.py
"""
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text

from app import create_app
from app.extensions import SessionLocal
from app.models import Result
from app.services.image.image_saver import save_image_file

BATCH = 200


def main():
    create_app()  # 建表 / 补 image_path 列 / 建图像目录

    db = SessionLocal()
    try:
        pending = db.query(Result).filter(Result.image_data.isnot(None)).filter(
            (Result.image_path.is_(None)) | (Result.image_path == '')
        )
        total = pending.count()
        print(f"待迁移行数: {total}")
        if total == 0:
            print("无需迁移。")
            return

        done = 0
        while True:
            rows = pending.limit(BATCH).all()
            if not rows:
                break
            for r in rows:
                try:
                    raw = base64.b64decode(r.image_data)
                    r.image_path = save_image_file(raw)
                    r.image_data = None
                except Exception as e:
                    print(f"行 id={r.id} 迁移失败: {e}")
            db.commit()
            done += len(rows)
            print(f"已迁移 {done}/{total}")

        print("迁移完成，开始收缩库文件...")
        try:
            db.execute(text('VACUUM'))
            print("VACUUM 完成。")
        except Exception as e:
            print(f"VACUUM 跳过（大库可稍后手动执行）: {e}")
    finally:
        db.close()


if __name__ == '__main__':
    main()
