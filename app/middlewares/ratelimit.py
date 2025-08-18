# app/middlewares/ratelimit.py
import time
from flask import jsonify, session
from app import server_session  # Redis session is configured
import redis, os

r = redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379/0"))

def rate_limit(limit=60, window=60):
    def decorator(fn):
        def wrapper(*args, **kwargs):
            user_id = session.get("user") or "anon"
            key = f"ratelimit:{user_id}:{int(time.time()/window)}"
            cur = r.incr(key)
            if cur == 1:
                r.expire(key, window)
            if cur > limit:
                return jsonify({"error": "rate_limited", "retry_in": r.ttl(key)}), 429
            return fn(*args, **kwargs)
        return wrapper
    return decorator
