# 导入系统库
import secrets

# 定义全局变量
# 每次启动随机生成的访问令牌，仅 app.py 持有，用于区分 pywebview 窗口与普通浏览器
ACCESS_TOKEN = secrets.token_urlsafe(32)
COOKIE_NAME = 'money_session'
