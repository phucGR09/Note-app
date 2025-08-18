from flask import Flask
from flask_pymongo import PyMongo
from flask_session import Session
from config import Config
import redis
import datetime as _dt
import re

mongo = PyMongo()
server_session = Session()

def format_markdown(content):
    """Format markdown content để hiển thị trong template"""
    if not content:
        return content
    
    # Bold text: **text** -> <strong>text</strong>
    content = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', content)
    # Italic text: *text* -> <em>text</em>
    content = re.sub(r'\*(.*?)\*', r'<em>\1</em>', content)
    # Code blocks: ```code``` -> <code>code</code>
    content = re.sub(r'```(.*?)```', r'<code class="code-block">\1</code>', content, flags=re.DOTALL)
    # Inline code: `code` -> <code>code</code>
    content = re.sub(r'`(.*?)`', r'<code>\1</code>', content)
    # Headers: ### text -> <h3>text</h3>
    content = re.sub(r'^### (.*$)', r'<h3>\1</h3>', content, flags=re.MULTILINE)
    content = re.sub(r'^## (.*$)', r'<h2>\1</h2>', content, flags=re.MULTILINE)
    content = re.sub(r'^# (.*$)', r'<h1>\1</h1>', content, flags=re.MULTILINE)
    # Line breaks: \n\n -> <br><br>
    content = re.sub(r'\n\n', '<br><br>', content)
    # Single line breaks: \n -> <br>
    content = re.sub(r'\n', '<br>', content)
    # Bullet points: - item -> <li>item</li>
    content = re.sub(r'^- (.*$)', r'<li>\1</li>', content, flags=re.MULTILINE)
    # Numbered lists: 1. item -> <li>item</li>
    content = re.sub(r'^\d+\. (.*$)', r'<li>\1</li>', content, flags=re.MULTILINE)
    # Links: [text](url) -> <a href="url">text</a>
    content = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2" target="_blank">\1</a>', content)
    
    # Wrap consecutive <li> elements in <ul>
    content = re.sub(r'(<li>.*</li>)', lambda m: '<ul>' + m.group(1) + '</ul>' if '<ul>' not in m.group(1) else m.group(1), content, flags=re.DOTALL)
    
    # Clean up extra br tags
    content = re.sub(r'<br><br><br>', '<br><br>', content)
    
    return content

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
    app.jinja_env.filters["format_markdown"] = format_markdown
    
    ensure_indexes(app)

    from .routes.auth import auth_bp
    from .routes.notes import notes_bp
    from .routes.statistic import statistic_bp
    from .routes.ai import ai_bp
    from .routes.tools import tools_bp
    from .routes.model import model_bp
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(notes_bp)
    app.register_blueprint(statistic_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(tools_bp)
    app.register_blueprint(model_bp)
    return app
