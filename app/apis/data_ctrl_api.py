# 导入第三方库
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, Query

# 导入自定义库
from app.extensions import get_rdbms
from app.schemas.money import SearchSchema
from app.cores.money import getMoneyPages, deleteMoney, deleteAllMoney, searchMoney, exportMoney

# 定义全局变量
router = APIRouter()


@router.post('/search',status_code=200, description='搜索点钞记录（服务端分页）')
def search(data: SearchSchema, db: Session = Depends(get_rdbms)):
    return searchMoney(data, data.skip, data.limit, db)


@router.get('/pages', status_code=200, description='分页获取所有点钞记录')
def pages(skip: int = Query(0, ge=0), limit: int = Query(10, gt=0), db: Session = Depends(get_rdbms)):
    return getMoneyPages(skip, limit, db)


# 注意：/delete/all 必须注册在 /delete/{id} 之前，否则会被解析为 id="all"
@router.delete('/delete/all', status_code=200, description='删除所有点钞记录')
def delete_all_money(db: Session = Depends(get_rdbms)):
    return deleteAllMoney(db)


@router.delete('/delete/{id}', status_code=200, description='删除点钞记录')
def delete_money(id: int, db: Session = Depends(get_rdbms)):
    return deleteMoney(id, db)


@router.post('/export', status_code=200, description='导出搜索出的点钞记录')
def export(data:SearchSchema, db: Session = Depends(get_rdbms)):
    return exportMoney(data, db)