from flask import Flask
from flask_pymongo import PyMongo
from flask_session import Session
from config import Config
import redis
import datetime as _dt

mongo = PyMongo()
server_session = Session()

def _timeago(dt: _dt.datetime | None) -> str:
    if not dt:
        return "chưa từng mở"
    now = _dt.datetime.utcnow()
    diff = int((now - dt).total_seconds())
    units = [(86400, "ngày"), (3600, "giờ"), (60, "phút"), (1, "giây")]
    for sec, name in units:
        if diff >= sec:
            val = diff // sec
            return f"{val} {name}"
    return "vừa xong"

def ensure_indexes(app):
    with app.app_context():
        # notes feed/indexes
        mongo.db.notes.create_index([("user_id", 1), ("created_at", -1)])
        mongo.db.notes.create_index([("user_id", 1), ("last_opened_at", -1)])
        mongo.db.notes.create_index([("view_count", -1)])
        # (để dành cho template nếu cần sau này)
        # mongo.db.note_templates.create_index([("is_active", 1), ("created_at", -1)])
        
def create_app():
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(Config)

    mongo.init_app(app)
    server_session.init_app(app)  # enable server-side session (Redis)

    # Redis client riêng cho app logic (khác Session)
    app.redis = redis.from_url(getattr(Config, "REDIS_APP_URL", None) or Config.SESSION_REDIS.connection_pool.connection_kwargs.get("url") or "redis://redis:6379/0")
    app.jinja_env.filters["timeago"] = _timeago
    
    ensure_indexes(app)

    from .routes.auth import auth_bp
    from .routes.notes import notes_bp
    from .routes.statistic import statistic_bp
    from .routes.ai import ai_bp
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(notes_bp)
    app.register_blueprint(statistic_bp)
    app.register_blueprint(ai_bp)
    return app
