import base64
import time
from datetime import datetime
from loguru import logger

from sqlalchemy import func, and_, text
from sqlalchemy.orm import Session

from app.models import Result
from app.schemas.money import SearchSchema
from app.responses import ResponseException
from app.utils.excel_service import export_to_excel
from app.services.image.image_saver import (
    read_image_bytes, delete_image_file, clear_all_image_files,
)

# 列表页总数缓存：避免每次翻页都对百万行做全表 count()。
# 写入是持续的，允许总数有几秒的过期，UI 展示可接受。
_COUNT_TTL = 3.0
_count_cache = {'value': 0, 'ts': 0.0}


def reset_count_cache():
    _count_cache['value'] = 0
    _count_cache['ts'] = 0.0


def _cached_total(db: Session) -> int:
    now = time.monotonic()
    if _count_cache['value'] == 0 or (now - _count_cache['ts']) > _COUNT_TTL:
        _count_cache['value'] = db.query(Result).count()
        _count_cache['ts'] = now
    return _count_cache['value']


def image_src_of(item: Result) -> str:
    """统一返回可直接用于 <img src> 的值：优先落盘文件 URL，兼容旧 base64。"""
    if item.image_path:
        return f"/images/{item.image_path}"
    if item.image_data:
        return f"data:image/bmp;base64,{item.image_data}"
    return ""


def serialize_result(item: Result) -> dict:
    """把 ORM 对象转为前端所需的扁平字典，列表查询不再回传 image_data 大字段。"""
    return {
        'id': item.id,
        'date': item.date,
        'time': item.time,
        'tf_flag': item.tf_flag,
        'valuta': item.valuta,
        'fsn_count': item.fsn_count,
        'money_flag': item.money_flag,
        'ver': item.ver,
        'undefine': item.undefine,
        'char_num': item.char_num,
        'sno': item.sno,
        'machine_number': item.machine_number,
        'reserve1': item.reserve1,
        'image_src': image_src_of(item),
        'currency_name': item.currency_name,
        'calc_time': item.calc_time,
        'create_at': item.create_at,
    }


def _build_search_query(db: Session, data: SearchSchema):
    """构造带过滤条件的查询（不执行），供分页查询与导出复用。"""
    q = db.query(Result)
    conditions = [Result.sno.like(f'%{data.q}%')]
    if data.code != "all":
        conditions.append(Result.tf_flag == data.code)
    if data.date_range:
        start_date = datetime.strptime(data.date_range[0], '%Y-%m-%d %H:%M:%S')
        end_date = datetime.strptime(data.date_range[1], '%Y-%m-%d %H:%M:%S')
        conditions.append(Result.create_at.between(start_date, end_date))
    return q.filter(and_(*conditions))


def getMoneyPages(skip: int, limit: int, db: Session):
    # 固定按id倒序，避免新记录写入时offset分页出现重复或漏行
    rows = db.query(Result).order_by(Result.id.desc()).offset(skip).limit(limit).all()
    return {"data": [serialize_result(r) for r in rows], "total": _cached_total(db)}


def searchMoney(data: SearchSchema, skip: int, limit: int, db: Session):
    """服务端分页搜索：只取一页，避免把几十万匹配行（含图像）一次性读进内存。"""
    query = _build_search_query(db, data).order_by(Result.id.desc())
    total = query.count()
    rows = query.offset(skip).limit(limit).all()
    return {"data": [serialize_result(r) for r in rows], "total": total}


def _excel_row(item: Result) -> dict:
    # Excel 的 S.N. Image 列需要图片字节（base64），落盘文件就读出来再编码
    img_b64 = ''
    if item.image_path:
        raw = read_image_bytes(item.image_path)
        if raw:
            img_b64 = base64.b64encode(raw).decode()
    elif item.image_data:
        img_b64 = item.image_data
    return {
        'Data&Time': datetime.fromisoformat(str(item.create_at)).strftime('%Y-%m-%d %H:%M:%S'),
        'Currency.': item.money_flag,
        'Denom.': item.valuta,
        'Version': item.ver,
        'Code': item.tf_flag,
        'Machine No.': item.machine_number,
        'S.N.': item.sno,
        'S.N. Image': img_b64,
    }


def iter_export_rows(data: SearchSchema, db: Session, batch: int = 500):
    """分批遍历导出所需行，避免一次性把全部匹配载入内存。"""
    query = _build_search_query(db, data).order_by(Result.id.asc())
    offset = 0
    while True:
        rows = query.offset(offset).limit(batch).all()
        if not rows:
            break
        for r in rows:
            yield _excel_row(r)
        offset += batch
        if len(rows) < batch:
            break


def deleteMoney(id: int, db: Session):
    item = db.query(Result).filter_by(id=id).first()
    if not item:
        raise ResponseException.HTTP_404_NOT_FOUND
    delete_image_file(item.image_path)
    db.delete(item)
    db.commit()
    reset_count_cache()
    return {'detail': '删除成功'}


def deleteAllMoney(db: Session):
    # 1. 统计当前条数
    deleted_count = db.query(Result).count()

    # 2. 删除全部点钞记录（config 表不动）
    db.query(Result).delete()
    db.commit()

    logger.info(f"deleted {deleted_count} money records from database")

    # 3. VACUUM 回收磁盘空间（SQLite 物理缩小文件）
    try:
        from app.extensions import engine
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("VACUUM"))
        logger.info("SQLite VACUUM completed, disk space reclaimed")
    except Exception as e:
        logger.warning(f"VACUUM failed (non-critical): {e}")

    return {'detail': '清理成功', 'deleted_count': deleted_count}


def exportMoney(data: SearchSchema, db: Session):
    excel_data = list(iter_export_rows(data, db))
    total = len(excel_data)
    logger.info(f"total of searched money: {total}")
    file_path = export_to_excel(excel_data, 'money_test')
    logger.info(f"file path: {file_path}")
    return {'detail': 'Export Successfully', 'file_path': file_path}
