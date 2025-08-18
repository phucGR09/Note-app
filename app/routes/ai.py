# app/routes/ai.py
from flask import Blueprint, request, jsonify, session
from app.utils.auth import login_required
from app.ai.rag import rag_answer
from app.ai.orchestrator import route_request
from app.middlewares.ratelimit import rate_limit

ai_bp = Blueprint("ai", __name__)

@ai_bp.post("/ai/ask")
@login_required
def ai_ask():
    """DEPRECATED: Sử dụng /ai/query thay thế"""
    data = request.get_json(silent=True) or {}
    q = (data.get("q") or "").strip()
    if not q:
        return jsonify({"error": "Thiếu câu hỏi"}), 400

    user_id = session["user"]
    try:
        out = rag_answer(user_id, q, top_k=6, min_conf=0.35)
        return jsonify(out)
    except Exception as e:
        return jsonify({"error": "RAG failed", "detail": str(e)}), 500

@ai_bp.post("/ai/query")
@rate_limit(limit=60, window=60)
@login_required
def ai_query():
    """Main AI endpoint - điều hướng tới RAG, Stats, hoặc Help"""
    data = request.get_json(silent=True) or {}
    q = (data.get("q") or "").strip()
    if not q:
        return jsonify({"error": "missing_query"}), 400
    
    user_id = session["user"]
    try:
        out = route_request(user_id, q)
        return jsonify(out), 200
    except Exception as e:
        return jsonify({"error": "AI query failed", "detail": str(e)}), 500