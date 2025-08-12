import os
from datetime import timedelta
import redis

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev_insecure_change_me")
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongo:27017/flasknote")

    # Session (server-side)
    SESSION_TYPE = "redis"
    SESSION_REDIS = redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379/0"))
    SESSION_PERMANENT = True
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    SESSION_USE_SIGNER = True              # ký session id
    SESSION_KEY_PREFIX = "sess:"

    # Cookie flags
    SESSION_COOKIE_NAME = "session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"        # prod có thể cân nhắc "Strict"
    SESSION_COOKIE_SECURE = False          # True nếu chạy HTTPS

    # Redis cho app logic (recent/popular)
    REDIS_APP_URL = os.getenv("REDIS_APP_URL")  # ví dụ redis://redis:6379/1