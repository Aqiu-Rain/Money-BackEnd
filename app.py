import threading

import webview
import uvicorn

from main import app
from app.utils.auth import ACCESS_TOKEN

# 启动服务
t = threading.Thread(target=uvicorn.run, args=(app,), kwargs={"host": "127.0.0.1", "port": 8000})
t.daemon = True
t.start()

webview.settings['ALLOW_DOWNLOADS'] = True
# 在PyWebview应用程序中加载FastAPI应用程序的URL，携带随机令牌，普通浏览器无令牌无法访问
webview.create_window('Cash Management SW_GRACETEK', f'http://127.0.0.1:8000/?token={ACCESS_TOKEN}', maximized=True, min_size=(1400, 800))
webview.start()