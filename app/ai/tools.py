# app/ai/tools.py
from datetime import datetime, timedelta
from app import mongo

ALLOWED_METRICS = {
    "notes.count_total",
    "notes.count_today",
    "notes.count_by_category",
    "notes.created_per_day",
    "users.login_count",
    "users.password_change_count",
    "notes.words_total",
}

def tool_stats(user_id: str, metric: str, filters: dict | None = None) -> dict:
    """
    Trả JSON với format: {"message": str, "data": dict, "metric": str, "ts": ISO}
    """
    print(f"🔍 DEBUG tool_stats: user_id={user_id}, metric={metric}, filters={filters}")
    
    if metric not in ALLOWED_METRICS:
        return {
            "message": f"Metric '{metric}' không được hỗ trợ",
            "data": {"error": "invalid_metric"},
            "metric": metric
        }

    f = filters or {}
    now = datetime.utcnow()
    db = mongo.db
    
    try:
        if metric == "notes.count_total":
            # Chỉ đếm notes chưa bị xóa
            v = db.notes.count_documents({
                "user_id": user_id,
                "$or": [
                    {"is_deleted": {"$exists": False}},
                    {"is_deleted": False}
                ]
            })
            print(f"🔍 DEBUG: Found {v} notes for user {user_id}")
            return {
                "message": f"Bạn có tổng cộng {v} ghi chú.",
                "data": {"count": v},
                "metric": metric,
                "ts": now.isoformat()
            }

        elif metric == "notes.count_today":
            start = datetime(now.year, now.month, now.day)
            v = db.notes.count_documents({
                "user_id": user_id, 
                "created_at": {"$gte": start},
                "$or": [
                    {"is_deleted": {"$exists": False}},
                    {"is_deleted": False}
                ]
            })
            return {
                "message": f"Hôm nay bạn đã tạo {v} ghi chú.",
                "data": {"count": v, "date": start.strftime("%Y-%m-%d")},
                "metric": metric,
                "ts": now.isoformat()
            }

        elif metric == "notes.count_by_category":
            pipeline = [
                {"$match": {
                    "user_id": user_id,
                    "$or": [
                        {"is_deleted": {"$exists": False}},
                        {"is_deleted": False}
                    ]
                }},
                {"$group": {"_id": "$category", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}},
            ]
            res = list(db.notes.aggregate(pipeline))
            total = sum(d["count"] for d in res)
            categories = [f"{d['_id']}: {d['count']}" for d in res]
            
            return {
                "message": f"Bạn có {total} ghi chú trong {len(res)} danh mục: {', '.join(categories)}",
                "data": {"total": total, "categories": res},
                "metric": metric,
                "ts": now.isoformat()
            }

        elif metric == "notes.created_per_day":
            days = int(f.get("days", 7))
            start = now - timedelta(days=days)
            pipeline = [
                {"$match": {
                    "user_id": user_id, 
                    "created_at": {"$gte": start},
                    "$or": [
                        {"is_deleted": {"$exists": False}},
                        {"is_deleted": False}
                    ]
                }},
                {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "count": {"$sum": 1}}},
                {"$sort": {"_id": 1}},
            ]
            res = list(db.notes.aggregate(pipeline))
            total = sum(d["count"] for d in res)
            
            return {
                "message": f"Trong {days} ngày qua, bạn đã tạo {total} ghi chú.",
                "data": {"days": days, "total": total, "daily_breakdown": res},
                "metric": metric,
                "ts": now.isoformat()
            }

        elif metric == "users.login_count":
            # Đếm số lần login từ collection login_sessions
            from bson import ObjectId
            try:
                user_oid = ObjectId(user_id)
                v = db.login_sessions.count_documents({"user_id": user_oid})
            except:
                v = 0
            
            return {
                "message": f"Bạn đã đăng nhập {v} lần.",
                "data": {"count": v},
                "metric": metric,
                "ts": now.isoformat()
            }

        elif metric == "users.password_change_count":
            # Lấy từ users collection (đã có sẵn field này)
            from bson import ObjectId
            try:
                user_oid = ObjectId(user_id)
                user_doc = db.users.find_one({"_id": user_oid})
                v = user_doc.get("password_change_count", 0) if user_doc else 0
            except:
                v = 0
                
            return {
                "message": f"Bạn đã đổi mật khẩu {v} lần.",
                "data": {"count": v},
                "metric": metric,
                "ts": now.isoformat()
            }

        elif metric == "notes.words_total":
            pipeline = [
                {"$match": {
                    "user_id": user_id,
                    "$or": [
                        {"is_deleted": {"$exists": False}},
                        {"is_deleted": False}
                    ]
                }},
                {"$project": {"w": {"$size": {"$split": [{"$ifNull": ["$content", ""]}, " "]}}}},
                {"$group": {"_id": None, "words": {"$sum": "$w"}}},
            ]
            agg = list(db.notes.aggregate(pipeline))
            v = (agg[0]["words"] if agg else 0)
            
            return {
                "message": f"Tổng số từ trong ghi chú của bạn: {v:,} từ.",
                "data": {"words": v},
                "metric": metric,
                "ts": now.isoformat()
            }

        else:
            return {
                "message": f"Metric '{metric}' chưa được implement.",
                "data": {"error": "not_implemented"},
                "metric": metric,
                "ts": now.isoformat()
            }
            
    except Exception as e:
        print(f"❌ DEBUG tool_stats error: {e}")
        return {
            "message": f"Lỗi khi lấy thống kê: {str(e)}",
            "data": {"error": str(e)},
            "metric": metric,
            "ts": now.isoformat()
        }

    
