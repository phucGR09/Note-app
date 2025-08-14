from pydoc import doc
from app.utils.feed import get_recent_for_user, get_popular
from flask import flash, send_from_directory, Blueprint, render_template, request, redirect, url_for, session, jsonify, current_app
from bson.objectid import ObjectId
from bson.errors import InvalidId
import datetime, time
from app import mongo
from app.utils.auth import login_required
from threading import Thread
from app.ai.rag import upsert_note as rag_upsert, delete_note as rag_delete, search

def _async(fn, *args, **kwargs):
    def wrapper():
        try:
            fn(*args, **kwargs)
        except Exception as e:
            # Log error thay vì silent fail
            current_app.logger.error(f"Background task failed: {e}")
    t = Thread(target=wrapper, daemon=True)
    t.start()

notes_bp = Blueprint("notes", __name__)

# FEED TỔNG HỢP (tất cả chủ đề của user)
@notes_bp.route("/", methods=["GET"])
@login_required
def index():
    q = request.args.get("q", "")
    query = {
        "user_id": session["user"],
        "$or": [
            {"is_deleted": {"$exists": False}},  # Chưa có field is_deleted (notes cũ)
            {"is_deleted": False}  # Hoặc is_deleted = False
        ]
    }
    if q:
        query["$and"] = [
            {
                "$or": [
                    {"is_deleted": {"$exists": False}},
                    {"is_deleted": False}
                ]
            },
            {
                "$or": [
                    {"title": {"$regex": q, "$options": "i"}},
                    {"content": {"$regex": q, "$options": "i"}}
                ]
            }
        ]
    notes = mongo.db.notes.find(query).sort("created_at", -1)

    # NEW: dữ liệu cho 2 thanh trượt
    recent_notes = get_recent_for_user(session["user"], limit=10)
    popular_notes = get_popular(session["user"], limit=10)  # hoặc get_popular(limit=10, window="today")
    return render_template("index.html", notes=notes, recent_notes=recent_notes, popular_notes=popular_notes, q=q)

# TRANG THEO CHỦ ĐỀ RIÊNG
@notes_bp.route("/category/<cat>", methods=["GET"])
@login_required
def category_view(cat):
    q = request.args.get("q", "")
    query = {
        "user_id": session["user"], 
        "category": cat,
        "$or": [
            {"is_deleted": {"$exists": False}},
            {"is_deleted": False}
        ]
    }
    if q:
        query["$and"] = [
            {
                "user_id": session["user"], 
                "category": cat,
                "$or": [
                    {"is_deleted": {"$exists": False}},
                    {"is_deleted": False}
                ]
            },
            {
                "$or": [
                    {"title": {"$regex": q, "$options": "i"}},
                    {"content": {"$regex": q, "$options": "i"}}
                ]
            }
        ]
    notes = mongo.db.notes.find(query).sort("created_at", -1)
    return render_template("category.html", notes=notes, cat=cat)

# TẠO NOTE (tổng hợp hoặc theo chủ đề nếu có ?category=)
@notes_bp.route("/create", methods=["GET", "POST"])
@login_required
def create():
    preset_cat = request.args.get("category")  # có thể None
    if request.method == "POST":
        category = request.form.get("category") or "general"
        color = request.form.get("color") or "#fef9c3"  # Default yellow color
        inserted = mongo.db.notes.insert_one({
            "user_id": session["user"],
            "title": request.form["title"],
            "content": request.form["content"],
            "category": category,
            "color": color,
            "created_at": datetime.datetime.utcnow(),
        })

        doc = mongo.db.notes.find_one({"_id": inserted.inserted_id})
        if doc:
            _async(rag_upsert, doc)

        # nếu tạo theo chủ đề -> quay lại trang chủ đề, ngược lại về feed tổng hợp
        flash("Tạo thành công!", "success")
        return redirect(url_for("notes.category_view", cat=category) if category else url_for("notes.index"))
    return render_template("create_note.html", preset_cat=preset_cat)

@notes_bp.route("/delete/<note_id>", methods=["POST"])
@login_required
def delete(note_id):
    try:
        user_id = session["user"]
        
        # Kiểm tra xem note có trong storage không
        user_doc = mongo.db.users.find_one({"_id": ObjectId(user_id)})
        stored_note_ids = user_doc.get("storage", []) if user_doc else []
        
        if note_id in stored_note_ids:
            # Note có trong storage, chỉ đánh dấu is_deleted = True
            mongo.db.notes.update_one(
                {"_id": ObjectId(note_id), "user_id": user_id},
                {"$set": {"is_deleted": True, "deleted_at": datetime.datetime.now()}}
            )
            flash("Ghi chú đã được xóa khỏi danh sách chính, nhưng vẫn được bảo vệ trong Storage", "info")
        else:
            # Note không có trong storage, xóa hoàn toàn
            mongo.db.notes.delete_one({"_id": ObjectId(note_id), "user_id": user_id})
            _async(rag_delete, note_id)
            flash("Đã xóa ghi chú", "success")
            
    except InvalidId:
        pass
    except Exception as e:
        flash(f"Có lỗi xảy ra: {str(e)}", "error")
        
    return redirect(url_for("notes.index"))

@notes_bp.route("/view/<note_id>", methods=["GET"])
@login_required
def view_note(note_id):
    try:
        note = mongo.db.notes.find_one({"_id": ObjectId(note_id), "user_id": session["user"]})
    except InvalidId:
        return redirect(url_for("notes.index"))
    if not note:
        return redirect(url_for("notes.index")) 
    
    # --- Hook ghi nhận lượt mở ---
    now = datetime.datetime.utcnow()
    mongo.db.notes.update_one(
        {"_id": note["_id"], "user_id": session["user"]},
        {
            "$inc": {"view_count": 1},
            "$set": {"last_opened_at": now}
        }
    )
    try:
        r = current_app.redis
        uid = session["user"]
        # Per-user recent: ZSET recent:{uid} -> score=epoch
        epoch = int(time.time())
        r.zadd(f"recent:{uid}", {str(note["_id"]): epoch})
        # Giữ tối đa 50 item mới nhất
        r.zremrangebyrank(f"recent:{uid}", 0, -51)

        # (Tuỳ chọn) Trending theo ngày: ZINCRBY popular:day:{YYYYMMDD}
        day_key = now.strftime("%Y%m%d")
        r.zincrby(f"popular:{uid}:day:{day_key}", 1, str(note["_id"]))  # was: popular:day:{YYYYMMDD}
    except Exception:
        # Không để lỗi Redis làm hỏng trải nghiệm xem note
        pass
    return render_template("view_note.html", note=note)

@notes_bp.route("/api/search", methods=["GET"])
@login_required
def semantic_search():
    query = request.args.get("q", "")
    if not query:
        return jsonify({"results": []})
    
    results = search(session["user"], query, top_k=10)
    return jsonify({"results": results})

@notes_bp.route("/api/ai/suggest", methods=["POST"])
@login_required
def ai_suggest():
    """AI đề xuất notes liên quan dựa trên context"""
    data = request.get_json()
    context = data.get("context", "")
    
    # Tìm notes liên quan
    related_notes = search(session["user"], context, top_k=3)
    
    # Gửi context + related_notes cho AI model (Ollama)
    # để sinh response thông minh
    return jsonify({"suggestions": related_notes})
# ========== API JSON NGAY TẠI /notes ==========
@notes_bp.get("/notes")
@login_required
def notes_json():
    """
    Trả JSON danh sách ghi chú theo user.
    Hỗ trợ: ?q=...&category=...&limit=...&skip=...
    """
    q = (request.args.get("q") or "").strip()
    cat = request.args.get("category")
    try:
        limit = min(int(request.args.get("limit", 20)), 100)
        skip = max(int(request.args.get("skip", 0)), 0)
    except ValueError:
        return jsonify({"error": "limit/skip must be integer"}), 400

    query = {"user_id": session["user"]}
    if cat:
        query["category"] = cat
    if q:
        query["$or"] = [
            {"title": {"$regex": q, "$options": "i"}},
            {"content": {"$regex": q, "$options": "i"}},
        ]

    cursor = mongo.db.notes.find(query).sort("created_at", -1).skip(skip).limit(limit)

    def serialize(doc):
        return {
            "id": str(doc["_id"]),
            "title": doc.get("title", ""),
            "content": doc.get("content", ""),
            "category": doc.get("category", "general"),
            "color": doc.get("color", "#fef9c3"),
            "created_at": doc.get("created_at"),
        }

    return jsonify({"items": [serialize(n) for n in cursor]})

# ========== EDIT ==========
@notes_bp.route("/edit/<note_id>", methods=["GET", "POST"])
@login_required
def edit(note_id):
    try:
        note = mongo.db.notes.find_one({"_id": ObjectId(note_id), "user_id": session["user"]})
    except InvalidId:
        return redirect(url_for("notes.index"))
    if not note:
        return redirect(url_for("notes.index"))

    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        content = request.form.get("content") or ""
        category = request.form.get("category") or note.get("category", "general")
        color = request.form.get("color") or (note.get("color") or "#fff3b0")

        if not title:
            # bắt buộc tiêu đề
            return render_template("edit_note.html", note=note, error="Tiêu đề không được để trống")

        # Cập nhật note trong MongoDB
        mongo.db.notes.update_one(
            {"_id": note["_id"]},
            {"$set": {
                "title": title, 
                "content": content, 
                "category": category,
                "color": color,
                "updated_at": datetime.datetime.utcnow()
            }}
        )
        
        # Lấy document đã được cập nhật để upsert vào RAG
        updated_doc = mongo.db.notes.find_one({"_id": ObjectId(note_id), "user_id": session["user"]})
        if updated_doc:
            # Async update RAG với document mới
            _async(rag_upsert, updated_doc)
            
        flash("Cập nhật thành công!", "success")
        return redirect(url_for("notes.category_view", cat=category) if category and category != "general" else url_for("notes.index"))

    return render_template("edit_note.html", note=note)

# ========== DUPLICATE ==========
@notes_bp.route("/duplicate/<note_id>", methods=["POST"])
@login_required
def duplicate(note_id):
    """
    Tạo bản sao của note (tiêu đề thêm ' (Copy)'), trả JSON id mới.
    """
    try:
        src = mongo.db.notes.find_one({"_id": ObjectId(note_id), "user_id": session["user"]})
    except InvalidId:
        return jsonify({"error": "invalid id"}), 400
    if not src:
        return jsonify({"error": "not found"}), 404

    new_doc = {
        "user_id": session["user"],
        "title": f"{src.get('title','')} (Copy)",
        "content": src.get("content", ""),
        "category": src.get("category", "general"),
        "color": src.get("color", "#fff3b0"),
        "created_at": datetime.datetime.utcnow(),
    }
    res = mongo.db.notes.insert_one(new_doc)
    if not res.acknowledged:
        flash("Không thể tạo bản sao ghi chú", "error")
        return jsonify({"error": "failed to create duplicate"}), 500
    doc = mongo.db.notes.find_one({"_id": res.inserted_id})
    _async(rag_upsert, doc)
    flash("Nhân bản thành công", "success")
    return jsonify({"id": str(res.inserted_id)})

# ========== ABOUT US PAGE ==========
@notes_bp.route("/about", methods=["GET"])
@login_required
def about_us():
    """
    Trang About Us với thông tin về ứng dụng
    """
    return render_template("about_us.html")
# ========== STORAGE API ENDPOINTS ==========

@notes_bp.route("/storage", methods=["GET"])
@login_required
def storage():
    """
    Trang hiển thị các notes đã được lưu vào storage
    """
    try:
        user_id = session["user"]
        q = request.args.get("q", "")
        
        # Lấy danh sách note IDs trong storage của user
        user_doc = mongo.db.users.find_one({"_id": ObjectId(user_id)})
        stored_note_ids = user_doc.get("storage", []) if user_doc else []
        
        if not stored_note_ids:
            # Không có notes trong storage
            return render_template("storage.html", notes=[], q=q)
        
        # Convert string IDs to ObjectId
        try:
            object_ids = [ObjectId(note_id) for note_id in stored_note_ids if ObjectId.is_valid(note_id)]
        except Exception:
            object_ids = []
        
        if not object_ids:
            return render_template("storage.html", notes=[], q=q)
        
        # Tìm các notes có ID trong storage (bao gồm cả notes đã bị xóa)
        query = {"_id": {"$in": object_ids}}
        if q:
            query["$and"] = [
                {"_id": {"$in": object_ids}},
                {"$or": [
                    {"title": {"$regex": q, "$options": "i"}},
                    {"content": {"$regex": q, "$options": "i"}}
                ]}
            ]
        
        notes = list(mongo.db.notes.find(query).sort("created_at", -1))
        
        return render_template("storage.html", notes=notes, q=q)
        
    except Exception as e:
        flash(f"Error loading storage: {str(e)}", "error")
        return render_template("storage.html", notes=[], q="")

@notes_bp.route("/api/storage/add/<note_id>", methods=["POST"])
@login_required
def add_to_storage(note_id):
    """
    API để thêm note vào storage của user
    """
    try:
        user_id = session["user"]
        
        # Kiểm tra note có tồn tại và thuộc về user không
        note = mongo.db.notes.find_one({
            "_id": ObjectId(note_id), 
            "user_id": user_id
        })
        
        if not note:
            return jsonify({"error": "Note not found or not accessible"}), 404
        
        # Thêm note_id vào storage array của user (tránh duplicate)
        result = mongo.db.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$addToSet": {"storage": note_id}}  # $addToSet tránh duplicate
        )
        
        # Kiểm tra xem có được thêm không
        if result.modified_count > 0:
            return jsonify({"success": True, "message": "Note added to storage"})
        else:
            return jsonify({"success": True, "message": "Note already in storage"})
        
    except InvalidId:
        return jsonify({"error": "Invalid note ID"}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@notes_bp.route("/api/storage/remove/<note_id>", methods=["POST"])
@login_required
def remove_from_storage(note_id):
    """
    API để xóa note khỏi storage của user
    """
    try:
        user_id = session["user"]
        
        # Xóa note_id khỏi storage array của user
        result = mongo.db.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$pull": {"storage": note_id}}
        )
        
        return jsonify({"success": True, "message": "Note removed from storage"})
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@notes_bp.route("/api/storage/check/<note_id>", methods=["GET"])
@login_required
def check_storage_status(note_id):
    """
    API để kiểm tra xem note có trong storage không
    """
    try:
        user_id = session["user"]
        user_doc = mongo.db.users.find_one({"_id": ObjectId(user_id)})
        stored_notes = user_doc.get("storage", []) if user_doc else []
        
        is_stored = note_id in stored_notes
        return jsonify({"is_stored": is_stored})
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

