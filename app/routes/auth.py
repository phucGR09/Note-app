from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from bson.objectid import ObjectId
from bson.errors import InvalidId
from app import mongo
from app.utils.auth import login_required
from datetime import datetime
import hashlib
auth_bp = Blueprint("auth", __name__)

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        if not username or not password:
            return render_template("register.html", error="Thiếu thông tin")

        if mongo.db.users.find_one({"username": username}):
            return render_template("register.html", error="Tên đăng nhập đã tồn tại")

        hashed = generate_password_hash(password)
        now = datetime.utcnow()
        user_data = {
            "username": username,
            "password": hashed,
            "created_at": now,
            "last_login": None,
            "last_password_change": now,
            "password_change_count": 0,
            "security_score": 50,
            "is_2fa_enabled": False
        }
        mongo.db.users.insert_one(user_data)
        flash("Đăng ký thành công. Hãy đăng nhập.", "success")
        return redirect(url_for("auth.login"))
    return render_template("register.html")

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        ip_address = request.environ.get('HTTP_X_FORWARDED_FOR', request.remote_addr)
        user_agent = request.headers.get('User-Agent', '')
        now = datetime.utcnow()
        
        # Ghi lại attempt
        user = mongo.db.users.find_one({"username": username})
        user_id = user["_id"] if user else None
        
        attempt_data = {
            "user_id": user_id,
            "ip_address": ip_address,
            "attempt_time": now,
            "is_successful": False,
            "failure_reason": None
        }
        
        if user and check_password_hash(user["password"], password):
            # Đăng nhập thành công
            attempt_data["is_successful"] = True
            mongo.db.login_attempts.insert_one(attempt_data)
            
            # Tạo session record
            device_type = get_device_type(user_agent)
            session_data = {
                "user_id": user["_id"],
                "ip_address": ip_address,
                "user_agent": user_agent,
                "device_type": device_type,
                "login_time": now,
                "logout_time": None,
                "session_duration": None,
                "is_active": True
            }
            session_id = mongo.db.login_sessions.insert_one(session_data).inserted_id
            
            # Cập nhật last_login
            mongo.db.users.update_one(
                {"_id": user["_id"]},
                {"$set": {"last_login": now}}
            )
            
            # Server-side session (Redis) -> chỉ lưu khóa/giá trị nhẹ nhàng
            session.clear()
            session["user"] = str(user["_id"])
            session["username"] = user["username"]
            session["session_id"] = str(session_id)
            session.permanent = True

            nxt = request.args.get("next")
            return redirect(nxt or url_for("notes.index"))
        else:
            # Đăng nhập thất bại
            if user:
                attempt_data["failure_reason"] = "wrong_password"
            else:
                attempt_data["failure_reason"] = "user_not_found"
            mongo.db.login_attempts.insert_one(attempt_data)
            
        flash("Tên đăng nhập hoặc mật khẩu không đúng", "error")
        return render_template("login.html")
    return render_template("login.html")

def get_device_type(user_agent):
    """Phân loại thiết bị dựa trên User-Agent"""
    if not user_agent:
        return "Unknown"
    
    user_agent_lower = user_agent.lower()
    if 'mobile' in user_agent_lower or 'android' in user_agent_lower or 'iphone' in user_agent_lower:
        return "Mobile"
    elif 'tablet' in user_agent_lower or 'ipad' in user_agent_lower:
        return "Tablet"
    else:
        return "Desktop"

@auth_bp.route("/logout")
def logout():
    # Cập nhật session record khi logout
    if "session_id" in session and "user" in session:
        session_id = session.get("session_id")
        now = datetime.utcnow()
        
        try:
            # Tìm session record
            session_record = mongo.db.login_sessions.find_one({"_id": ObjectId(session_id)})
            if session_record and session_record.get("login_time"):
                # Tính session duration
                login_time = session_record["login_time"]
                duration = (now - login_time).total_seconds()
                
                # Cập nhật logout info
                mongo.db.login_sessions.update_one(
                    {"_id": ObjectId(session_id)},
                    {"$set": {
                        "logout_time": now,
                        "session_duration": duration,
                        "is_active": False
                    }}
                )
        except (InvalidId, Exception):
            # Nếu có lỗi, vẫn tiếp tục logout
            pass
    
    session.clear()
    return redirect(url_for("auth.login"))

@auth_bp.route("/change_password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old_password = request.form["old_password"]
        new_password = request.form["new_password"]
        confirm_password = request.form.get("confirm_password")
        

        if not old_password or not new_password:
            flash("Thiếu thông tin bắt buộc", "error")
            return render_template("change_password.html")

        if confirm_password is not None and new_password != confirm_password:
            flash("Mật khẩu xác nhận không khớp", "error")
            return render_template("change_password.html")
        
        user_id = session.get("user")
        user = mongo.db.users.find_one({"_id": ObjectId(user_id)})
        
        if not user or not check_password_hash(user["password"], old_password):
            flash("Mật khẩu cũ không đúng", "error")
            return render_template("change_password.html")

        if not new_password:
            flash("Mật khẩu mới không được để trống", "error")
            return render_template("change_password.html")

        hashed_new = generate_password_hash(new_password)
        now = datetime.utcnow()
        
        # Cập nhật mật khẩu và thông tin tracking
        update_data = {
            "password": hashed_new,
            "last_password_change": now,
            "$inc": {"password_change_count": 1}
        }
        
        # Tính security score dựa trên độ mạnh mật khẩu
        security_score = calculate_password_strength(new_password)
        update_data["security_score"] = security_score
        
        mongo.db.users.update_one({"_id": ObjectId(user_id)}, {"$set": update_data})
        flash("Đổi mật khẩu thành công", "success")
        return redirect(url_for("auth.me"))

    return render_template("change_password.html")

def calculate_password_strength(password):
    """Tính điểm bảo mật của mật khẩu (0-100)"""
    score = 0
    
    # Độ dài
    if len(password) >= 8:
        score += 20
    if len(password) >= 12:
        score += 10
        
    # Có chữ hoa
    if any(c.isupper() for c in password):
        score += 15
        
    # Có chữ thường
    if any(c.islower() for c in password):
        score += 15
        
    # Có số
    if any(c.isdigit() for c in password):
        score += 15
        
    # Có ký tự đặc biệt
    if any(not c.isalnum() for c in password):
        score += 25
    
    return min(100, score)

@auth_bp.get("/me")
@login_required
def me():
    return render_template("me.html")
        
@auth_bp.route("/delete_account", methods=["POST"])
@login_required
def delete_account():
    user_id = session.get("user")
    if not user_id:
        return redirect(url_for("auth.login"))

    mongo.db.users.delete_one({"_id": ObjectId(user_id)})
    mongo.db.notes.delete_many({"user_id": user_id})
    
    session.clear()
    flash("Tài khoản đã được xóa thành công", "success")
    return redirect(url_for("auth.register"))