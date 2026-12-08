
# 导入系统库
import os
import uvicorn

# 导入第三方库
from fastapi import HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse

# 导入自定义库
from app import create_app
from app.settings import STATIC_DIR, IMAGE_STORE_DIR
from app.utils.auth import ACCESS_TOKEN, COOKIE_NAME


# 定义全局变量
app = create_app()


@app.get('/')
def index(token: str = None):
    # 仅app.py持有启动令牌，校验通过后写入cookie并重定向，避免令牌留在地址栏
    if token is not None:
        if token != ACCESS_TOKEN:
            raise HTTPException(status_code=403, detail='forbidden')
        resp = RedirectResponse(url='/')
        resp.set_cookie(COOKIE_NAME, token, httponly=True, samesite='lax')
        return resp
    with open(os.path.join(STATIC_DIR, 'index.html'), encoding='utf-8') as f:
        return HTMLResponse(f.read())


# 注意：/路由必须先于静态目录挂载注册，否则会被Mount("/")抢先匹配
app.mount("/images", StaticFiles(directory=IMAGE_STORE_DIR), name="images")
app.mount("/assets", StaticFiles(directory=os.path.join(STATIC_DIR, 'assets')), name="assets")
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="ui")


# 启动服务
if __name__ == "__main__":
    # uvicorn.run("main:app", port=8000, reload=False)
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
