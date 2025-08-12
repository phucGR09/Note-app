from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from bson.objectid import ObjectId
from bson.errors import InvalidId
from datetime import datetime, timedelta
from app import mongo
from app.utils.auth import login_required
import collections
statistic_bp = Blueprint("statistic", __name__)

def calculate_login_stats(user_id, today_start, week_start, month_start):
    """Tính thống kê đăng nhập"""
    # Đăng nhập hôm nay
    today_logins = mongo.db.login_sessions.count_documents({
        "user_id": ObjectId(user_id),
        "login_time": {"$gte": today_start}
    })
    
    # Đăng nhập tuần này
    week_logins = mongo.db.login_sessions.count_documents({
        "user_id": ObjectId(user_id),
        "login_time": {"$gte": week_start}
    })
    
    # Đăng nhập tháng này
    month_logins = mongo.db.login_sessions.count_documents({
        "user_id": ObjectId(user_id),
        "login_time": {"$gte": month_start}
    })
    
    # Tổng số lần đăng nhập
    total_logins = mongo.db.login_sessions.count_documents({
        "user_id": ObjectId(user_id)
    })
    
    # Số lần đăng nhập thất bại
    failed_attempts = mongo.db.login_attempts.count_documents({
        "user_id": ObjectId(user_id),
        "is_successful": False
    })
    
    # Số thiết bị khác nhau
    unique_devices = len(mongo.db.login_sessions.distinct("device_type", {"user_id": ObjectId(user_id)}))
    
    # IP gần nhất
    latest_session = mongo.db.login_sessions.find_one(
        {"user_id": ObjectId(user_id)},
        sort=[("login_time", -1)]
    )
    latest_ip = latest_session.get("ip_address", "N/A") if latest_session else "N/A"

    return {
        "today_logins": today_logins,
        "week_logins": week_logins,
        "month_logins": month_logins,
        "total_logins": total_logins,
        "failed_attempts": failed_attempts,
        "unique_devices": unique_devices,
        "latest_ip": latest_ip
    }

def calculate_security_stats(user, user_id):
    """Tính thống kê bảo mật"""
    # Số lần đổi mật khẩu
    password_changes = user.get("password_change_count", 0)
    
    # Lần đổi mật khẩu gần nhất
    last_password_change = user.get("last_password_change")
    if last_password_change:
        days_since_change = (datetime.utcnow() - last_password_change).days
    else:
        days_since_change = None
    
    # Điểm bảo mật
    security_score = user.get("security_score", 0)
    
    # 2FA status
    is_2fa_enabled = user.get("is_2fa_enabled", False)

    return {
        "password_changes": password_changes,
        "last_password_change": last_password_change,
        "days_since_password_change": days_since_change,
        "security_score": security_score,
        "is_2fa_enabled": is_2fa_enabled
    }

def calculate_session_stats(user_id, today_start, week_start):
    """Tính thống kê phiên làm việc"""
    # Thời gian phiên trung bình
    sessions = list(mongo.db.login_sessions.find({
        "user_id": ObjectId(user_id),
        "session_duration": {"$exists": True, "$gt": 0}
    }))
    
    if sessions:
        avg_session_duration = sum(s.get("session_duration", 0) for s in sessions) / len(sessions)
        avg_session_minutes = avg_session_duration / 60
    else:
        avg_session_minutes = 0
    
    # Phiên dài nhất
    longest_session = max((s.get("session_duration", 0) for s in sessions), default=0) / 60
    
    # Số phiên hiện tại đang hoạt động
    active_sessions = mongo.db.login_sessions.count_documents({
        "user_id": ObjectId(user_id),
        "is_active": True
    })

    return {
        "avg_session_minutes": round(avg_session_minutes, 1),
        "longest_session_minutes": round(longest_session, 1),
        "active_sessions": active_sessions
    }

def calculate_account_stats(user):
    """Tính thống kê tài khoản"""
    # Tuổi tài khoản
    created_at = user.get("created_at")
    if created_at:
        account_age_days = (datetime.utcnow() - created_at).days
    else:
        account_age_days = 0
    
    # Lần đăng nhập gần nhất
    last_login = user.get("last_login")

    return {
        "created_at": created_at,
        "account_age_days": account_age_days,
        "last_login": last_login
    }
@statistic_bp.route("/profile_stats", methods=["GET"])
@login_required
def profile_stats():
    user_id = session.get("user")
    if not user_id:
        flash("Bạn cần đăng nhập để xem thông tin cá nhân", "warning")
        return redirect(url_for("auth.login"))
    try:
        user = mongo.db.users.find_one({"_id": ObjectId(user_id)})
        if not user:
            flash("Không tìm thấy người dùng", "danger")
            return redirect(url_for("notes.index"))
        now = datetime.utcnow()
        today_starts = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_starts = today_starts - timedelta(days=today_starts.weekday())
        month_starts = today_starts.replace(day=1)

        # 1. Thống kê đăng nhập
        login_stats = calculate_login_stats(user_id, today_starts, week_starts, month_starts)

        # 2. Thống kê bảo mật
        security_stats = calculate_security_stats(user, user_id)
        
        # 3. Thống kê phiên làm việc
        session_stats = calculate_session_stats(user_id, today_starts, week_starts)
        
        # 4. Thống kê tài khoản
        account_stats = calculate_account_stats(user)

        stats = {
            **login_stats,
            **security_stats,
            **session_stats,
            **account_stats
        }
        return render_template("profile_stats.html", stats=stats, user=user)
    
    except InvalidId:
        flash("ID không hợp lệ", "danger")
        return redirect(url_for("notes.index"))
    except Exception as e:
        flash(f"Lỗi hệ thống: {str(e)}", "danger")
        return redirect(url_for("notes.index"))

@statistic_bp.route("/resource_stats", methods=["GET"])
@login_required
def resource_stats():
    user_id = session.get("user")
    if not user_id:
        return redirect(url_for("auth.login"))

    try:
        # Tính toán thống kê notes
        notes_stats = calculate_notes_stats(user_id)
        category_stats = calculate_category_stats(user_id)
        color_stats = calculate_color_stats(user_id)
        time_stats = calculate_time_stats(user_id)
        activity_stats = calculate_activity_stats(user_id)

        stats = {
            **notes_stats,
            **category_stats,
            **color_stats,
            **time_stats,
            **activity_stats
        }

        return render_template("resource_stats.html", stats=stats)

    except Exception as e:
        flash("Có lỗi khi tải thống kê tài nguyên", "error")
        return redirect(url_for("notes.index"))

def calculate_notes_stats(user_id):
    """Tính thống kê tổng quan về notes"""
    query = {"user_id": user_id}
    
    # Tổng số notes
    total_notes = mongo.db.notes.count_documents(query)
    
    # Notes có nội dung
    notes_with_content = mongo.db.notes.count_documents({
        **query,
        "content": {"$ne": ""}
    })
    
    # Độ dài trung bình
    pipeline = [
        {"$match": query},
        {"$project": {
            "title_length": {"$strLenCP": {"$ifNull": ["$title", ""]}},
            "content_length": {"$strLenCP": {"$ifNull": ["$content", ""]}}
        }},
        {"$group": {
            "_id": None,
            "avg_title_length": {"$avg": "$title_length"},
            "avg_content_length": {"$avg": "$content_length"},
            "total_chars": {"$sum": {"$add": ["$title_length", "$content_length"]}}
        }}
    ]
    
    result = list(mongo.db.notes.aggregate(pipeline))
    if result:
        avg_title_length = round(result[0].get("avg_title_length", 0), 1)
        avg_content_length = round(result[0].get("avg_content_length", 0), 1)
        total_chars = result[0].get("total_chars", 0)
    else:
        avg_title_length = avg_content_length = total_chars = 0

    # Notes được xem nhiều nhất
    most_viewed = mongo.db.notes.find_one(
        query,
        sort=[("view_count", -1)]
    )
    max_views = most_viewed.get("view_count", 0) if most_viewed else 0

    return {
        "total_notes": total_notes,
        "notes_with_content": notes_with_content,
        "empty_notes": total_notes - notes_with_content,
        "avg_title_length": avg_title_length,
        "avg_content_length": avg_content_length,
        "total_chars": total_chars,
        "max_views": max_views
    }

def calculate_category_stats(user_id):
    """Thống kê theo chủ đề"""
    pipeline = [
        {"$match": {"user_id": user_id}},
        {"$group": {
            "_id": "$category",
            "count": {"$sum": 1},
            "total_views": {"$sum": {"$ifNull": ["$view_count", 0]}},
            "avg_title_length": {"$avg": {"$strLenCP": {"$ifNull": ["$title", ""]}}},
            "latest_created": {"$max": "$created_at"}
        }},
        {"$sort": {"count": -1}}
    ]
    
    categories = list(mongo.db.notes.aggregate(pipeline))
    
    # Format dữ liệu cho biểu đồ
    category_data = []
    category_labels = []
    category_colors = []
    
    # Màu cho từng category
    category_color_map = {
        "general": "#fef9c3",
        "study": "#bbf7d0", 
        "work": "#bae6fd",
        "food": "#fbcfe8",
        "shopping": "#fed7aa",
        "other": "#ddd6fe"
    }
    
    for cat in categories:
        cat_name = cat["_id"] or "general"
        category_labels.append(cat_name.title())
        category_data.append(cat["count"])
        category_colors.append(category_color_map.get(cat_name, "#f3f4f6"))

    return {
        "categories": categories,
        "category_chart_data": category_data,
        "category_chart_labels": category_labels,
        "category_chart_colors": category_colors,
        "total_categories": len(categories)
    }

def calculate_color_stats(user_id):
    """Thống kê theo màu sắc notes"""
    pipeline = [
        {"$match": {"user_id": user_id}},
        {"$group": {
            "_id": "$color",
            "count": {"$sum": 1}
        }},
        {"$sort": {"count": -1}}
    ]
    
    colors = list(mongo.db.notes.aggregate(pipeline))
    
    color_data = []
    color_labels = []
    color_values = []
    
    # Tên màu cho từng mã màu
    color_name_map = {
        "#fef9c3": "Yellow",
        "#bbf7d0": "Green",
        "#bae6fd": "Blue", 
        "#fbcfe8": "Pink",
        "#fed7aa": "Orange",
        "#ddd6fe": "Purple"
    }
    
    for color in colors:
        color_code = color["_id"]
        color_name = color_name_map.get(color_code, "Other")
        color_labels.append(color_name)
        color_data.append(color["count"])
        color_values.append(color_code)

    return {
        "colors": colors,
        "color_chart_data": color_data,
        "color_chart_labels": color_labels, 
        "color_chart_colors": color_values
    }

def calculate_time_stats(user_id):
    """Thống kê theo thời gian"""
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())
    month_start = today_start.replace(day=1)
    year_start = today_start.replace(month=1, day=1)

    query = {"user_id": user_id}

    # Notes theo khoảng thời gian
    today_notes = mongo.db.notes.count_documents({
        **query,
        "created_at": {"$gte": today_start}
    })
    
    week_notes = mongo.db.notes.count_documents({
        **query, 
        "created_at": {"$gte": week_start}
    })
    
    month_notes = mongo.db.notes.count_documents({
        **query,
        "created_at": {"$gte": month_start}
    })
    
    year_notes = mongo.db.notes.count_documents({
        **query,
        "created_at": {"$gte": year_start}
    })

    # Notes theo ngày trong tuần qua (cho biểu đồ line)
    daily_stats = []
    for i in range(7):
        day_start = today_start - timedelta(days=i)
        day_end = day_start + timedelta(days=1)
        day_count = mongo.db.notes.count_documents({
            **query,
            "created_at": {"$gte": day_start, "$lt": day_end}
        })
        daily_stats.append({
            "date": day_start.strftime("%Y-%m-%d"),
            "day_name": day_start.strftime("%a"),
            "count": day_count
        })
    
    daily_stats.reverse()  # Sắp xếp từ cũ đến mới

    return {
        "today_notes": today_notes,
        "week_notes": week_notes,
        "month_notes": month_notes,
        "year_notes": year_notes,
        "daily_stats": daily_stats
    }

def calculate_activity_stats(user_id):
    """Thống kê hoạt động"""
    query = {"user_id": user_id}
    
    # Tổng lượt xem
    pipeline = [
        {"$match": query},
        {"$group": {
            "_id": None,
            "total_views": {"$sum": {"$ifNull": ["$view_count", 0]}},
            "avg_views": {"$avg": {"$ifNull": ["$view_count", 0]}}
        }}
    ]
    
    result = list(mongo.db.notes.aggregate(pipeline))
    if result:
        total_views = result[0].get("total_views", 0)
        avg_views = round(result[0].get("avg_views", 0), 1)
    else:
        total_views = avg_views = 0

    # Note được tạo gần nhất và lâu nhất
    newest_note = mongo.db.notes.find_one(
        query,
        sort=[("created_at", -1)]
    )
    
    oldest_note = mongo.db.notes.find_one(
        query,
        sort=[("created_at", 1)]
    )

    # Thời gian viết note trung bình (ước tính dựa trên độ dài)
    pipeline = [
        {"$match": query},
        {"$project": {
            "content_words": {
                "$size": {
                    "$split": [{"$ifNull": ["$content", ""]}, " "]
                }
            }
        }},
        {"$group": {
            "_id": None,
            "avg_words": {"$avg": "$content_words"},
            "total_words": {"$sum": "$content_words"}
        }}
    ]
    
    word_stats = list(mongo.db.notes.aggregate(pipeline))
    if word_stats:
        avg_words = round(word_stats[0].get("avg_words", 0), 1)
        total_words = word_stats[0].get("total_words", 0)
    else:
        avg_words = total_words = 0

    return {
        "total_views": total_views,
        "avg_views": avg_views,
        "newest_note": newest_note,
        "oldest_note": oldest_note,
        "avg_words_per_note": avg_words,
        "total_words": total_words
    }