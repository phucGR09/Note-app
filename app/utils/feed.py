# app/utils/feed.py
from typing import List, Optional
from bson.objectid import ObjectId
from flask import current_app
from app import mongo

def _map_order(docs, id_order: List[str]):
    # Duy trì thứ tự theo danh sách id_order
    idx = {str(d["_id"]): d for d in docs}
    return [idx[_id] for _id in id_order if _id in idx]

def get_recent_for_user(user_id: str, limit: int = 10):
    """
    Lấy danh sách note gần đây của user.
    Ưu tiên Redis ZSET recent:{user_id}, fallback Mongo last_opened_at.
    """
    ids = []
    try:
        r = current_app.redis
        ids = r.zrevrange(f"recent:{user_id}", 0, limit - 1)
        ids = [i.decode("utf-8") if isinstance(i, bytes) else i for i in ids]
    except Exception:
        ids = []

    if ids:
        cursor = mongo.db.notes.find({
            "_id": {"$in": [ObjectId(i) for i in ids]},
            "user_id": user_id
        })
        docs = list(cursor)
        return _map_order(docs, ids)

    # Fallback Mongo
    cursor = mongo.db.notes.find({"user_id": user_id}) \
        .sort("last_opened_at", -1).limit(limit)
    return list(cursor)

def get_popular(user_id: str, limit: int = 10, window: Optional[str] = None):
    """
    Popular notes của CHÍNH user.
    window=None  -> dùng Mongo view_count (lọc theo user_id).
    window="today" -> đọc Redis popular:{user_id}:day:{YYYYMMDD}.
    """
    if window == "today":
        from datetime import datetime
        day_key = datetime.utcnow().strftime("%Y%m%d")
        try:
            r = current_app.redis
            ids = r.zrevrange(f"popular:{user_id}:day:{day_key}", 0, limit - 1)
            ids = [i.decode("utf-8") if isinstance(i, bytes) else i for i in ids]
            if ids:
                cursor = mongo.db.notes.find({
                    "_id": {"$in": [ObjectId(i) for i in ids]},
                    "user_id": user_id
                })
                docs = list(cursor)
                return _map_order(docs, ids)
        except Exception:
            pass

    # Fallback Mongo: LỌC THEO USER
    cursor = mongo.db.notes.find({"user_id": user_id}).sort("view_count", -1).limit(limit)
    return list(cursor)
