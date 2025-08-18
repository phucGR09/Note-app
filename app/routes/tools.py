# app/routes/tools.py
from flask import Blueprint, request, jsonify, session
from app.utils.auth import login_required
from app.ai.tools import tool_stats, ALLOWED_METRICS

tools_bp = Blueprint("tools", __name__)

@tools_bp.post("/api/tools/stats")
@login_required
def api_tool_stats():
    """Direct stats endpoint - được gọi từ UI hoặc orchestrator"""
    data = request.get_json(silent=True) or {}
    metric = (data.get("metric") or "").strip()
    filters = data.get("filters") or {}
    user_id = session["user"]
    
    try:
        out = tool_stats(user_id, metric, filters)
        return jsonify(out), (200 if "error" not in out else 400)
    except Exception as e:
        return jsonify({"error": "Stats failed", "detail": str(e)}), 500

@tools_bp.get("/api/tools/metrics")
@login_required 
def list_available_metrics():
    """Liệt kê các metrics có sẵn"""
    return jsonify({
        "available_metrics": list(ALLOWED_METRICS),
        "examples": [
            {"metric": "notes.count_total", "description": "Tổng số notes"},
            {"metric": "notes.count_by_category", "description": "Số notes theo category"},
            {"metric": "notes.created_per_day", "filters": {"days": 7}, "description": "Notes tạo trong 7 ngày"}
        ]
    })
