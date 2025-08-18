# Nâng cấp orchestrator.py với phân loại thông minh

import re
import time
from app.ai.tools import tool_stats
from app.ai.rag import rag_answer

# Patterns cho stats (thống kê)
STAT_PATTERNS = [
    (re.compile(r"\b(có bao nhiêu|số lượng|đếm|tổng cộng|tổng số|tất cả).*\b(notes?|ghi chú)\b", re.I), ("notes.count_total", {})),
    (re.compile(r"\b(hôm nay|today|ngày hôm nay|notes hôm nay).*\b(notes?|ghi chú)?\b", re.I), ("notes.count_today", {})),
    (re.compile(r"\b(theo (chủ đề|danh mục)|category|phân loại|loại nào|nhóm nào).*\b(notes?|ghi chú)?\b", re.I), ("notes.count_by_category", {})),
    (re.compile(r"\b(\d+)\s*(ngày|days?).*\b(notes?|ghi chú)?\b", re.I), ("notes.created_per_day", None)),
    (re.compile(r"\b(thống kê|stats|báo cáo|summary|tổng kết).*\b(notes?|ghi chú)?\b", re.I), ("notes.count_by_category", {})),
    (re.compile(r"\b(tuần|week|tháng|month).*\b(notes?|ghi chú)?\b", re.I), ("notes.count_by_category", {})),
]

# Patterns cho help (hỗ trợ)
HELP_PATTERNS = [
    re.compile(r"\b(help|trợ giúp|hướng dẫn|giúp đỡ|support)\b", re.I),
    re.compile(r"\b(làm sao|cách nào|how to|hướng dẫn).*\b(tạo|create|add|thêm|xóa|delete|sửa|edit)\b", re.I),
    re.compile(r"\b(chào|hi|hello|xin chào|hey|good morning|good evening)\b", re.I),
    re.compile(r"\b(tính năng|feature|chức năng|có thể làm gì|can do)\b", re.I),
    re.compile(r"\b(hướng dẫn sử dụng|user guide|manual|tutorial)\b", re.I),
]

# Keywords cho content search (RAG)
CONTENT_KEYWORDS = [
    "nội dung", "content", "về", "liên quan", "tìm", "search", "find",
    "note nào", "ghi chú nào", "có note", "có ghi chú", 
    "đã viết", "đã ghi", "từng", "trước đây", "đã từng",
    "sẽ", "will", "plan", "kế hoạch", "dự định",
    "ở đâu", "where", "làm gì", "what", "when", "khi nào",
    "đi chơi", "travel", "du lịch", "trip", "vacation",
    "học", "study", "work", "làm việc", "project", "dự án"
]

def classify_intent_advanced(question: str) -> dict:
    """
    Phân loại intent nâng cao với độ tin cậy
    Returns: {"intent": str, "confidence": float, "matched_patterns": list}
    """
    q_lower = question.lower().strip()
    
    # Check stats patterns
    stats_matches = []
    for pattern, action in STAT_PATTERNS:
        if pattern.search(question):
            stats_matches.append(pattern.pattern)
    
    # Check help patterns  
    help_matches = []
    for pattern in HELP_PATTERNS:
        if pattern.search(question):
            help_matches.append(pattern.pattern)
    
    # Check content keywords
    content_score = sum(1 for keyword in CONTENT_KEYWORDS if keyword in q_lower)
    
    # Decision logic với confidence
    if stats_matches:
        return {
            "intent": "stats",
            "confidence": 0.9,
            "matched_patterns": stats_matches,
            "reasoning": "Matched statistical query patterns"
        }
    
    if help_matches:
        return {
            "intent": "help", 
            "confidence": 0.85,
            "matched_patterns": help_matches,
            "reasoning": "Matched help/guidance patterns"
        }
    
    # Content-based classification
    if content_score >= 2 or any(keyword in q_lower for keyword in ["note", "ghi chú", "nội dung"]):
        return {
            "intent": "rag",
            "confidence": 0.7 + min(content_score * 0.1, 0.2),
            "matched_patterns": [f"content_keywords: {content_score}"],
            "reasoning": f"Content search - {content_score} keywords matched"
        }
    
    # Default to RAG for any question
    return {
        "intent": "rag",
        "confidence": 0.5,
        "matched_patterns": [],
        "reasoning": "Default to content search"
    }

def classify_intent(question: str) -> str:
    """Wrapper for backward compatibility"""
    result = classify_intent_advanced(question)
    return result["intent"]

def route_request(user_id: str, question: str) -> dict:
    """Route request với AI processing nâng cao"""
    import time
    start_ms = int(time.time() * 1000)
    
    # Phân loại intent nâng cao
    classification = classify_intent_advanced(question)
    intent = classification["intent"]
    
    print(f"🔍 DEBUG: Question: '{question}'")
    print(f"🔍 DEBUG: Classification: {classification}")
    
    try:
        if intent == "stats":
            return handle_stats_request(user_id, question, start_ms, classification)
            
        elif intent == "help":
            return handle_help_request(question, start_ms, classification)
            
        else:  # intent == "rag"
            return handle_content_request(user_id, question, start_ms, classification)
            
    except Exception as e:
        end_ms = int(time.time() * 1000)
        print(f"❌ DEBUG: Route error: {str(e)}")
        return {
            "error": f"Xin lỗi, có lỗi xảy ra khi xử lý câu hỏi của bạn: {str(e)}",
            "intent": intent,
            "question": question,
            "latency_ms": end_ms - start_ms,
            "classification": classification
        }

def handle_stats_request(user_id: str, question: str, start_ms: int, classification: dict) -> dict:
    """Xử lý requests về thống kê"""
    print(f"📊 DEBUG: Handling stats request")
    
    # Tìm metric phù hợp
    for pattern, (metric, filters) in STAT_PATTERNS:
        if pattern.search(question):
            print(f"🔍 DEBUG: Matched pattern, calling tool_stats with metric: {metric}")
            
            if metric == "notes.created_per_day" and filters is None:
                # Extract số ngày từ regex
                match = re.search(r"(\d+)\s*(ngày|days?)", question, re.I)
                days = int(match.group(1)) if match else 7
                filters = {"days": days}
            
            result = tool_stats(user_id, metric, filters)
            print(f"🔍 DEBUG: tool_stats result: {result}")
            
            end_ms = int(time.time() * 1000)
            return {
                "answer": format_stats_answer(result, question),
                "data": result.get("data", {}),
                "intent": "stats",
                "metric": metric,
                "latency_ms": end_ms - start_ms,
                "classification": classification,
                "debug_result": result
            }
    
    # Fallback cho stats
    print(f"🔍 DEBUG: No specific pattern matched, using fallback stats")
    result = tool_stats(user_id, "notes.count_total", {})
    end_ms = int(time.time() * 1000)
    return {
        "answer": format_stats_answer(result, question),
        "data": result.get("data", {}),
        "intent": "stats",
        "latency_ms": end_ms - start_ms,
        "classification": classification
    }

def handle_help_request(question: str, start_ms: int, classification: dict) -> dict:
    """Xử lý requests về hỗ trợ"""
    print(f"❓ DEBUG: Handling help request")
    
    q_lower = question.lower()
    
    # Contextual help responses
    if any(word in q_lower for word in ["tạo", "create", "add", "thêm"]):
        answer = """🆕 **Cách tạo ghi chú mới:**

📝 **Tạo ghi chú thường:**
• Nhấn nút ➕ trên trang chủ
• Chọn danh mục phù hợp (Học tập, Công việc, Cá nhân...)
• Nhập tiêu đề và nội dung
• Lưu lại là xong! ✅

🏷️ **Mẹo hay:**
• Sử dụng hashtag #tag để dễ tìm kiếm
• Viết tiêu đề ngắn gọn, súc tích
• Chia nhỏ nội dung thành đoạn dễ đọc

Bạn có cần hướng dẫn chi tiết nào khác không? 😊"""

    elif any(word in q_lower for word in ["tìm", "search", "find"]):
        answer = """🔍 **Cách tìm kiếm ghi chú:**

**Tìm kiếm thông minh:**
• Gõ từ khóa vào ô tìm kiếm
• Tìm theo danh mục: "Ghi chú học tập"
• Tìm theo thời gian: "Ghi chú tuần này"

**Với AI Assistant:**
• "Tìm ghi chú về Python"
• "Có ghi chú nào về du lịch không?"
• "Note nào nói về dự án web?"

🎯 **Mẹo tìm kiếm hiệu quả:**
• Sử dụng từ khóa cụ thể
• Kết hợp nhiều từ khóa
• Thử cách diễn đạt khác nhau"""

    elif any(word in q_lower for word in ["chào", "hi", "hello"]):
        answer = """👋 **Chào bạn! Rất vui được gặp!**

🤖 **Tôi là AI Assistant của Note App**, có thể giúp bạn:

📊 **Thống kê:** "Tôi có bao nhiêu ghi chú?", "Ghi chú hôm nay"
🔍 **Tìm kiếm:** "Tìm ghi chú về Python", "Note nào về du lịch?"
❓ **Hỗ trợ:** "Cách tạo ghi chú?", "Làm sao xóa note?"

💡 **Bắt đầu ngay:** Hãy thử hỏi tôi bất cứ điều gì về ghi chú của bạn!

*Ví dụ: "Tôi có bao nhiêu ghi chú về học tập?"* 😊"""

    else:
        answer = """❓ **Hướng dẫn sử dụng Note App**

🏠 **Trang chủ:**
• Xem tổng quan tất cả ghi chú
• Lọc theo danh mục, thời gian
• Tìm kiếm nhanh

📝 **Quản lý ghi chú:**
• ➕ Tạo mới: Nhấn nút "Thêm ghi chú"
• ✏️ Chỉnh sửa: Click vào ghi chú cần sửa
• 🗑️ Xóa: Dùng menu ba chấm

🤖 **AI Assistant:**
• Hỏi thống kê: "Tôi có bao nhiêu note?"
• Tìm kiếm: "Ghi chú nào về Python?"
• Hỗ trợ: "Cách sử dụng tính năng X?"

💡 **Mẹo:** Thử hỏi tôi bất cứ điều gì, tôi sẽ cố gắng giúp bạn! 😊"""
    
    end_ms = int(time.time() * 1000)
    return {
        "answer": answer,
        "intent": "help",
        "latency_ms": end_ms - start_ms,
        "classification": classification
    }

def handle_content_request(user_id: str, question: str, start_ms: int, classification: dict) -> dict:
    """Xử lý requests về nội dung (RAG)"""
    print(f"🔍 DEBUG: Handling content request")
    
    # Preprocess question for better search
    processed_question = preprocess_question(question)
    print(f"🔍 DEBUG: Processed question: '{processed_question}'")
    
    # Get RAG result
    result = rag_answer(user_id, processed_question, top_k=8, min_conf=0.3)
    
    # Format the answer for better presentation
    if result.get("answer"):
        result["answer"] = format_rag_answer(result["answer"], result.get("citations", []))
    
    end_ms = int(time.time() * 1000)
    result["intent"] = "rag"
    result["latency_ms"] = end_ms - start_ms
    result["classification"] = classification
    result["processed_question"] = processed_question
    
    return result

def preprocess_question(question: str) -> str:
    """Tiền xử lý câu hỏi để tìm kiếm tốt hơn"""
    
    # Chuẩn hóa các cách hỏi phổ biến
    replacements = {
        r"\b(notes? nào|ghi chú nào)\b": "nội dung",
        r"\b(có notes?|có ghi chú)\b": "tìm",
        r"\b(đã từng|trước đây|đã)\b": "",
        r"\b(sẽ|will|dự định|kế hoạch)\b": "về",
        r"\b(ở đâu|where)\b": "địa điểm",
        r"\b(làm gì|what|hoạt động)\b": "công việc",
        r"\b(khi nào|when)\b": "thời gian",
    }
    
    processed = question
    for pattern, replacement in replacements.items():
        processed = re.sub(pattern, replacement, processed, flags=re.I)
    
    # Loại bỏ stop words không cần thiết
    stop_words = ["tôi", "tớ", "mình", "của", "là", "có", "được", "và", "thì", "để"]
    words = processed.split()
    filtered_words = [w for w in words if w.lower() not in stop_words or len(w) <= 2]
    
    return " ".join(filtered_words).strip()

def format_stats_answer(result: dict, question: str) -> str:
    """Format stats answer với emoji và cấu trúc đẹp"""
    message = result.get("message", "Không có dữ liệu")
    data = result.get("data", {})
    
    # Thêm emoji và format dựa trên loại stats
    if "tổng" in message.lower() or "total" in message.lower():
        return f"📊 **Thống kê tổng quan:**\n\n{message}\n\n💡 *Bạn đang quản lý khá tốt ghi chú của mình!*"
    elif "hôm nay" in message.lower():
        return f"📅 **Ghi chú hôm nay:**\n\n{message}\n\n🎯 *Keep it up! Ghi chú đều đặn sẽ giúp bạn tổ chức tốt hơn.*"
    elif "danh mục" in message.lower() or "category" in message.lower():
        return f"🏷️ **Phân bố theo danh mục:**\n\n{message}\n\n📈 *Sự đa dạng này cho thấy bạn có nhiều sở thích và lĩnh vực quan tâm!*"
    else:
        return f"📊 **Kết quả thống kê:**\n\n{message}"

def format_rag_answer(answer: str, citations: list) -> str:
    """Format RAG answer với markdown và cấu trúc đẹp hơn"""
    
    # Cải thiện line breaks và formatting
    formatted = answer.replace("\\n", "\n").replace("**", "**").strip()
    
    # Thêm line breaks cho readability
    formatted = re.sub(r"\.(\s*)([A-ZÁÊĐÔĂÂ])", r".\n\n\2", formatted)
    formatted = re.sub(r":(\s*)([A-ZÁÊĐÔĂÂ])", r":\n\n\2", formatted)
    
    # Format citations nếu có
    if citations and len(citations) > 0:
        formatted += "\n\n---\n\n🔗 **Nguồn tham khảo:**\n"
        for i, cite in enumerate(citations[:3], 1):
            title = cite.get("title", "Ghi chú")
            category = cite.get("category", "")
            score = cite.get("score", 0)
            
            category_emoji = {
                "study": "📚", "work": "💼", "personal": "👤", 
                "food": "🍜", "travel": "✈️", "general": "📝"
            }.get(category.lower(), "📄")
            
            formatted += f"\n{category_emoji} **[{i}] {title}**"
            if category:
                formatted += f" *(Danh mục: {category})*"
            if score > 0.5:
                formatted += f" - Độ liên quan: {score:.1%}"
    
    return formatted