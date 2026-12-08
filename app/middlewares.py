# 导入系统库
import os
from urllib.parse import parse_qs

# 导入第三方库
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware as cors_middleware
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse

# 导入自定义库
from app.settings import Settings
from app.utils.auth import ACCESS_TOKEN, COOKIE_NAME


def add_cors_middleware(app: FastAPI, settings: Settings):
    app.add_middleware(
        cors_middleware,
        allow_origins=settings.CORS_MIDDLEWARE.ALLOW_ORIGINS,
        allow_credentials=settings.CORS_MIDDLEWARE.ALLOW_CREDENTIALS,
        allow_methods=settings.CORS_MIDDLEWARE.ALLOW_METHODS,
        allow_headers=settings.CORS_MIDDLEWARE.ALLOW_HEADERS,
    )


class AuthMiddleware:
    '''纯ASGI中间件：仅允许持有令牌的pywebview窗口访问，普通浏览器一律拒绝'''

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        # lifespan等非请求事件直接放行
        if scope['type'] not in ('http', 'websocket'):
            await self.app(scope, receive, send)
            return

        # 开发调试开关：设置环境变量 MONEY_DISABLE_AUTH=1 可临时关闭校验
        if os.environ.get('MONEY_DISABLE_AUTH') == '1':
            await self.app(scope, receive, send)
            return

        # 首页携带正确令牌时放行，由路由写入cookie后重定向
        if scope['type'] == 'http' and scope['path'] == '/':
            query = parse_qs(scope.get('query_string', b'').decode())
            if query.get('token', [''])[0] == ACCESS_TOKEN:
                await self.app(scope, receive, send)
                return

        # 其余请求必须携带有效cookie（同源请求由浏览器/webview自动携带）
        token = None
        cookie_header = Headers(scope=scope).get('cookie') or ''
        for pair in cookie_header.split(';'):
            name, _, value = pair.strip().partition('=')
            if name == COOKIE_NAME:
                token = value
                break

        if token == ACCESS_TOKEN:
            await self.app(scope, receive, send)
            return

        # 拒绝访问
        if scope['type'] == 'websocket':
            await send({'type': 'websocket.close', 'code': 1008})
        else:
            response = PlainTextResponse('Forbidden', status_code=403)
            await response(scope, receive, send)


def add_auth_middleware(app: FastAPI):
    app.add_middleware(AuthMiddleware)

