from pydantic import BaseModel
from typing import List


class SearchSchema(BaseModel):
    date_range: List[str] = None
    q: str
    code: str = "all"
    # 服务端分页参数：搜索结果不再一次性全量返回
    skip: int = 0
    limit: int = 28
