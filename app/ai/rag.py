# app/ai/rag.py
import os, re, math, datetime, hashlib
from typing import List, Dict
from qdrant_client import QdrantClient
from qdrant_client.http import models as qm
from sentence_transformers import SentenceTransformer
import tiktoken
import requests
from app import mongo

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
RAG_ENV = os.getenv("RAG_ENV", "dev")
COLLECTION = f"notes_{RAG_ENV}"
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434")

def clean_response(text: str) -> str:
    """Làm sạch response để tự nhiên hơn"""
    if not text:
        return text
    
    # Loại bỏ các phần prompt bị lặp lại
    text = re.sub(r'Câu hỏi:.*', '', text, flags=re.DOTALL)
    text = re.sub(r'QUAN TRỌNG:.*', '', text, flags=re.DOTALL)
    text = re.sub(r'Hãy trả lời.*', '', text, flags=re.DOTALL)
    
    # Loại bỏ các header cứng nhắc
    text = re.sub(r'=== .* ===\s*', '', text)
    text = re.sub(r'Note \[\d+\]:.*?\n', '', text)
    
    # Loại bỏ nhiều dòng trống
    text = re.sub(r'\n\s*\n+', '\n\n', text)
    
    # Trim whitespace
    text = text.strip()
    
    return text

# ---- 1) Embedding model (384-d)
_model = None

def retrieve_dense(user_id: str, query: str, top_k=8):
    ensure_collection()
    qv = embed([query])[0]
    res = qdrant().search(
        collection_name=COLLECTION,
        query_vector=qv,
        limit=top_k,
        query_filter=qm.Filter(
            must=[qm.FieldCondition(key="user_id", match=qm.MatchValue(value=str(user_id)))]
        )
    )
    out = []
    for r in res:
        p = r.payload or {}
        out.append({
            "note_id": p.get("note_id"),
            "title": p.get("title"),
            "text": p.get("text"),
            "score_dense": float(r.score),
            "chunk_id": p.get("chunk_id", 0),
        })
    return out

def retrieve_bm25(user_id: str, query: str, top_k=8):
    # Cần text index trên Mongo như hướng dẫn
    cur = mongo.db.notes.find(
        {"user_id": user_id, "$text": {"$search": query}},
        {"score": {"$meta": "textScore"}, "title": 1, "content": 1, "category": 1}
    ).sort([("score", {"$meta": "textScore"})]).limit(top_k)
    results = list(cur)
    if not results:
        return []
    max_sc = max([n.get("score", 0) for n in results]) or 1.0

    out = []
    for n in results:
        text = (n.get("content") or "")[:800]  # pseudo-chunk ngắn
        out.append({
            "note_id": str(n["_id"]),
            "title": n.get("title"),
            "text": text,
            "score_bm25": float(n.get("score", 0)),
            "score_bm25_norm": float(n.get("score", 0))/max_sc
        })
    return out

def hybrid_retrieve(user_id: str, query: str, top_k=4, use_bm25=True, alpha=0.7):
    dense = retrieve_dense(user_id, query, top_k=top_k)
    if not use_bm25:
        # Chuẩn hoá dense theo min-max local
        if dense:
            s = [d["score_dense"] for d in dense]
            lo, hi = min(s), max(s)
            for d in dense:
                d["score"] = (d["score_dense"]-lo)/(hi-lo+1e-9)
        return sorted(dense, key=lambda x: x["score"], reverse=True)[:top_k]

    bm25 = retrieve_bm25(user_id, query, top_k=top_k)
    # map note_id -> best bm25 score
    bm25_map = {b["note_id"]: b for b in bm25}

    # min-max dense
    if dense:
        s = [d["score_dense"] for d in dense]
        lo, hi = min(s), max(s)
    for d in dense:
        d["dense_norm"] = (d["score_dense"]-lo)/(hi-lo+1e-9)
        b = bm25_map.get(d["note_id"])
        b_norm = b["score_bm25_norm"] if b else 0.0
        d["score"] = alpha*d["dense_norm"] + (1-alpha)*b_norm

    # thêm các bm25 không nằm trong dense
    dense_ids = {d["note_id"] for d in dense}
    extra = []
    for b in bm25:
        if b["note_id"] not in dense_ids:
            extra.append({
                "note_id": b["note_id"], "title": b["title"], "text": b["text"],
                "score_dense": 0.0, "dense_norm": 0.0,
                "score": (1-alpha)*b["score_bm25_norm"], "chunk_id": 0
            })

    allc = dense + extra
    # (tuỳ chọn) MMR đơn giản: ưu tiên khác note_id
    seen = set()
    fused = []
    for c in sorted(allc, key=lambda x: x["score"], reverse=True):
        if c["note_id"] in seen: 
            continue
        seen.add(c["note_id"])
        fused.append(c)
        if len(fused) >= top_k:
            break
    return fused

def compose_prompt(user_question: str, contexts: list):
    """Tạo prompt đơn giản và tập trung cho model nhỏ"""
    
    # Debug: In ra contexts nhận được
    print(f"🔍 COMPOSE_PROMPT DEBUG:")
    print(f"Question: {user_question}")
    print(f"Received {len(contexts)} contexts:")
    for i, ctx in enumerate(contexts):
        print(f"  Context {i+1}: '{ctx.get('title', 'No title')}' (score: {ctx.get('score', 0):.3f})")
        print(f"    Text preview: {str(ctx.get('text', ''))[:100]}...")
        print()
    
    # Chỉ lấy context tốt nhất để tránh confuse model
    if not contexts:
        return "Không tìm thấy thông tin.", []
    
    # Lấy context có điểm cao nhất
    best_context = contexts[0]
    title = best_context.get('title', 'Ghi chú')
    content = best_context.get('text', '')
    
    # Nếu có nhiều contexts có điểm cao, lấy thêm 1 context nữa
    extra_context = ""
    if len(contexts) > 1 and contexts[1].get('score', 0) >= 0.7:
        extra_title = contexts[1].get('title', '')
        extra_content = contexts[1].get('text', '')[:100] + "..."
        extra_context = f"\n\nThông tin bổ sung từ \"{extra_title}\": {extra_content}"
    
    # Prompt đơn giản và trực tiếp
    prompt = f"""Bạn là trợ lý thân thiện. Hãy trả lời dựa vào thông tin sau:

**{title}**: {content}{extra_context}

Câu hỏi: {user_question}

Hãy trả lời một cách tự nhiên và hữu ích."""
    
    # Debug: In ra prompt cuối cùng
    print(f"🚀 SIMPLIFIED PROMPT:")
    print("="*50)
    print(prompt)
    print("="*50)
    
    # Tạo citations đơn giản
    cites = [{
        "idx": 1,
        "note_id": best_context.get("note_id"),
        "title": best_context.get("title"),
        "category": best_context.get("category", "Tổng hợp"),
        "score": round(best_context.get("score", 0), 2),
        "priority": "high"
    }]
    
    if len(contexts) > 1 and contexts[1].get('score', 0) >= 0.7:
        cites.append({
            "idx": 2,
            "note_id": contexts[1].get("note_id"),
            "title": contexts[1].get("title"),
            "category": contexts[1].get("category", "Tổng hợp"),
            "score": round(contexts[1].get("score", 0), 2),
            "priority": "medium"
        })
    
    return prompt, cites

def call_ollama(prompt: str, model="gemma:2b", temperature=0.3, max_tokens=200, timeout=120):
    """Gọi Ollama với parameters tối ưu cho model nhỏ"""
    url = f"{OLLAMA_HOST}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
            "top_p": 0.9,
            "num_predict": max_tokens,
            "repeat_penalty": 1.1,
            "stop": ["Câu hỏi:", "QUAN TRỌNG:", "==="]  # Tránh model lặp lại prompt
        }
    }
    
    print(f"🤖 CALLING OLLAMA: model={model}, temp={temperature}, max_tokens={max_tokens}")
    
    try:
        r = requests.post(url, json=payload, timeout=timeout)
        r.raise_for_status()
        j = r.json()
        
        raw_response = j.get("response", "").strip()
        print(f"🤖 RAW MODEL RESPONSE:")
        print("="*50)
        print(raw_response)
        print("="*50)
        
        # Kiểm tra chất lượng response
        if len(raw_response) < 15 or "thông tin liên quan" in raw_response.lower():
            print("⚠️ Model response quality poor")
            return None  # Trigger fallback
            
        return raw_response
        
    except Exception as e:
        print(f"❌ Ollama error: {e}")
        return None  # Trigger fallback

def rag_answer(user_id: str, question: str, top_k=4, min_conf=0.35):
    """RAG pipeline với ưu tiên notes điểm cao"""
    # Retrieve contexts với top_k nhỏ để tập trung
    contexts = hybrid_retrieve(user_id, question, top_k=top_k, use_bm25=True, alpha=0.7)
    
    if not contexts:
        return {
            "answer": "Xin lỗi, tôi không tìm thấy thông tin liên quan trong ghi chú của bạn. Bạn có thể thử đặt câu hỏi khác hoặc tạo ghi chú mới về chủ đề này.",
            "citations": [],
            "found_contexts": 0
        }
    
    # Phân loại contexts theo điểm số
    high_quality = [ctx for ctx in contexts if ctx.get("score", 0) >= 0.8]
    medium_quality = [ctx for ctx in contexts if 0.5 <= ctx.get("score", 0) < 0.8]
    low_quality = [ctx for ctx in contexts if ctx.get("score", 0) < 0.5]
    
    print(f"🔍 RAG Debug: High({len(high_quality)}), Medium({len(medium_quality)}), Low({len(low_quality)})")
    for ctx in contexts:
        print(f"  - {ctx.get('title', 'No title')}: {ctx.get('score', 0):.3f}")
    
    # Logic xử lý dựa trên chất lượng contexts
    if high_quality:
        # Có notes chất lượng cao - tập trung vào chúng
        good_contexts = high_quality[:2]  # Chỉ lấy 2 best
        if medium_quality:
            good_contexts.extend(medium_quality[:1])  # Thêm 1 medium để tham khảo
        confidence_msg = "high"
        
    elif medium_quality:
        # Chỉ có notes chất lượng trung bình
        good_contexts = medium_quality[:3]
        confidence_msg = "medium"
        
    elif low_quality:
        # Chỉ có notes chất lượng thấp
        good_contexts = low_quality[:2]
        confidence_msg = "low"
        
    else:
        return {
            "answer": f"Tôi tìm thấy một số thông tin liên quan nhưng độ tin cậy không cao. Bạn có thể thử đặt câu hỏi cụ thể hơn về: {', '.join([ctx.get('title', 'ghi chú') for ctx in contexts[:3]])}",
            "citations": [],
            "found_contexts": len(contexts)
        }
    
    # Generate answer with enhanced prompt
    try:
        prompt, citations = compose_prompt(question, good_contexts)
        
        # Điều chỉnh model params dựa trên confidence - đơn giản hơn
        if confidence_msg == "high":
            temperature = 0.2  # Ít creative khi có info chính xác
            max_tokens = 200
        elif confidence_msg == "medium": 
            temperature = 0.3  # Cân bằng
            max_tokens = 180
        else:
            temperature = 0.4  # Creative hơn khi info ít
            max_tokens = 150
        
        llm_response = call_ollama(
            prompt, 
            model="gemma:2b", 
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=120 
        )
        
        # Kiểm tra nếu model response không tốt, dùng fallback
        if llm_response is None or len(llm_response.strip()) < 20:
            print("⚠️ Using content fallback due to poor model response")
            
            # Fallback: Trả lời trực tiếp từ content tốt nhất
            best_ctx = good_contexts[0]
            title = best_ctx.get('title', 'Ghi chú')
            content = best_ctx.get('text', '')
            
            # Tạo câu trả lời thân thiện từ content
            if any(word in question.lower() for word in ['là ai', 'bạn bè', 'danh sách', 'có ai']):
                natural_answer = f"Theo ghi chú **{title}**, danh sách bao gồm:\n\n{content}"
            elif any(word in question.lower() for word in ['thông tin', 'chi tiết', 'nội dung']):
                natural_answer = f"Thông tin từ ghi chú **{title}**:\n\n{content}"
            else:
                natural_answer = f"Từ ghi chú **{title}**: {content}"
        else:
            # Làm sạch response từ model
            natural_answer = clean_response(llm_response.strip())
        
        # Thêm metadata về confidence - đơn giản hơn
        confidence_note = ""
        if confidence_msg == "low":
            confidence_note = "\n\n💡 *Lưu ý: Thông tin này có độ liên quan không cao. Bạn có thể tạo ghi chú chi tiết hơn về chủ đề này.*"
        elif confidence_msg == "medium":
            confidence_note = "\n\n📋 *Thông tin dựa trên ghi chú có độ liên quan trung bình. Có thể cần thêm chi tiết.*"
        
        return {
            "answer": natural_answer + confidence_note,
            "citations": citations,
            "found_contexts": len(good_contexts),
            "confidence": confidence_msg,
            "question": question,
            "total_contexts": len(contexts),
            "score_distribution": {
                "high": len(high_quality),
                "medium": len(medium_quality), 
                "low": len(low_quality)
            }
        }
        
    except Exception as e:
        # Enhanced fallback với ưu tiên
        print(f"❌ LLM Error: {str(e)}")
        
        fallback_answer = ""
        if high_quality:
            fallback_answer = "📋 **Thông tin chính từ ghi chú liên quan cao:**\n\n"
            for i, ctx in enumerate(high_quality[:2], 1):
                fallback_answer += f"**{i}. {ctx.get('title', 'Ghi chú')}** (Điểm: {ctx.get('score', 0):.2f})\n"
                fallback_answer += f"{ctx.get('text', '')[:250]}...\n\n"
        else:
            fallback_answer = "📋 **Thông tin từ ghi chú liên quan:**\n\n"
            for i, ctx in enumerate(good_contexts[:2], 1):
                fallback_answer += f"**{i}. {ctx.get('title', 'Ghi chú')}** (Điểm: {ctx.get('score', 0):.2f})\n"
                fallback_answer += f"{ctx.get('text', '')[:200]}...\n\n"
        
        citations = []
        for i, ctx in enumerate(good_contexts, 1):
            citations.append({
                "idx": i, 
                "note_id": ctx.get("note_id"), 
                "title": ctx.get("title"),
                "category": ctx.get("category", "Tổng hợp"),
                "score": round(ctx.get("score", 0), 2),
                "priority": "high" if ctx.get("score", 0) >= 0.8 else "medium"
            })
        
        return {
            "answer": fallback_answer + "\n\n⚠️ *AI không khả dụng, hiển thị thông tin trực tiếp từ ghi chú.*",
            "citations": citations,
            "error": f"LLM không khả dụng: {str(e)}",
            "found_contexts": len(good_contexts),
            "confidence": confidence_msg
        }
def get_embedder():
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    return _model

# ---- 2) Qdrant client
_client = None
def qdrant() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(url=QDRANT_URL, timeout=30)
    return _client

# ---- 3) Ensure collection
def ensure_collection():
    # Test embedding model
    try:
        get_embedder().encode(["test"], normalize_embeddings=True)
    except Exception as e:
        raise RuntimeError(f"Embedding model failed: {e}")
    
    cli = qdrant()
    existing = [c.name for c in cli.get_collections().collections]
    if COLLECTION not in existing:
        cli.create_collection(
            collection_name=COLLECTION,
            vectors_config=qm.VectorParams(
                size=384,
                distance=qm.Distance.COSINE
            )
        )
        print(f"✅ Created collection: {COLLECTION}")
        # Tạo index cho payload filter nhanh theo user_id, note_id
        cli.create_payload_index(COLLECTION, field_name="user_id", field_schema=qm.PayloadSchemaType.KEYWORD)
        cli.create_payload_index(COLLECTION, field_name="note_id", field_schema=qm.PayloadSchemaType.KEYWORD)

def _generate_point_id(note_id: str, chunk_idx: int) -> int:
    """
    Tạo point ID duy nhất từ note_id và chunk_idx
    Sử dụng hash để đảm bảo ID là unsigned integer
    """
    combined = f"{note_id}:{chunk_idx}"
    # Tạo hash và chuyển thành unsigned integer
    hash_obj = hashlib.md5(combined.encode())
    # Lấy 8 bytes đầu và convert thành int
    return int.from_bytes(hash_obj.digest()[:8], byteorder='big')

def cleanup_model():
    global _model
    if _model is not None:
        del _model
        _model = None

# ---- 4) Clean text
TAG_RE = re.compile(r"<[^>]+>")
def clean_text(s: str) -> str:
    s = TAG_RE.sub(" ", s or "")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

# ---- 5) Tokenizer & chunking
def _count_tokens(text: str, enc=None) -> int:
    enc = enc or tiktoken.get_encoding("cl100k_base")
    return len(enc.encode(text))

def chunk_text(text: str, target_tokens=450, overlap=100) -> List[str]:
    """
    Trả về danh sách chunk (~300-600 tokens, mặc định 450, overlap 100).
    Chia theo đoạn/câu để hạn chế cắt giữa chừng.
    """
    enc = tiktoken.get_encoding("cl100k_base")
    text = clean_text(text)
    if not text:
        return []

    # Tách đoạn theo dòng trống
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, buf, buf_tokens = [], [], 0

    for para in paras:
        ptok = _count_tokens(para, enc)
        # nếu đoạn quá dài -> cắt mềm theo câu
        if ptok > target_tokens:
            sentences = re.split(r"(?<=[\.!?…])\s+", para)
            for sent in sentences:
                stok = _count_tokens(sent, enc)
                if buf_tokens + stok > target_tokens and buf:
                    chunks.append(" ".join(buf))
                    # tạo overlap
                    if overlap > 0:
                        overlap_text = _overlap_tail(chunks[-1], enc, overlap)
                        buf, buf_tokens = [overlap_text], _count_tokens(overlap_text, enc)
                    else:
                        buf, buf_tokens = [], 0
                buf.append(sent)
                buf_tokens += stok
        else:
            # đoạn vừa -> nhét vào buffer
            if buf_tokens + ptok > target_tokens and buf:
                chunks.append(" ".join(buf))
                if overlap > 0:
                    overlap_text = _overlap_tail(chunks[-1], enc, overlap)
                    buf, buf_tokens = [overlap_text], _count_tokens(overlap_text, enc)
                else:
                    buf, buf_tokens = [], 0
            buf.append(para)
            buf_tokens += ptok

    if buf:
        chunks.append(" ".join(buf))
    return chunks

def _overlap_tail(text: str, enc, overlap_tokens: int) -> str:
    ids = enc.encode(text)
    tail = ids[-overlap_tokens:] if len(ids) > overlap_tokens else ids
    return enc.decode(tail)

# ---- 6) Embedding (batch)
def embed(texts: List[str]) -> List[List[float]]:
    model = get_embedder()
    # batch encode
    return model.encode(texts, normalize_embeddings=True).tolist()

# ---- 7) Upsert & Delete
def upsert_note(note: Dict) -> int:
    """
    note: Mongo doc có keys: _id, user_id, title, content, category, created_at
    Trả về số điểm upsert.
    """
    ensure_collection()
    cli = qdrant()

    # Tạo chunks
    chunks = chunk_text(note.get("content") or "")
    if not chunks:
        chunks = [clean_text((note.get("title") or ""))] if note.get("title") else []

    vecs = embed(chunks)
    now_iso = datetime.datetime.utcnow().isoformat()

    note_id = str(note["_id"])
    user_id = str(note["user_id"])
    base_payload = {
        "note_id": note_id,
        "user_id": user_id,
        "title": note.get("title", ""),
        "category": note.get("category", "general"),
        "created_at": (note.get("created_at") or datetime.datetime.utcnow()).isoformat()
    }

    points = []
    for i, (txt, vec) in enumerate(zip(chunks, vecs)):
        payload = dict(base_payload)
        payload["chunk_id"] = i
        payload["text"] = txt
        
        # Sử dụng hash để tạo point ID hợp lệ
        point_id = _generate_point_id(note_id, i)
        
        points.append(
            qm.PointStruct(
                id=point_id,  # Sử dụng integer ID thay vì string
                vector=vec,
                payload=payload
            )
        )

    # Xóa chunks cũ của note trước khi upsert (idempotent)
    cli.delete(
        collection_name=COLLECTION,
        points_selector=qm.FilterSelector(
            filter=qm.Filter(
                must=[qm.FieldCondition(key="note_id", match=qm.MatchValue(value=note_id))]
            )
        ),
        wait=True
    )
    if points:
        cli.upsert(collection_name=COLLECTION, points=points, wait=True)
    return len(points)

def delete_note(note_id: str):
    ensure_collection()
    qdrant().delete(
        collection_name=COLLECTION,
        points_selector=qm.FilterSelector(
            filter=qm.Filter(
                must=[qm.FieldCondition(key="note_id", match=qm.MatchValue(value=str(note_id)))]
            )
        ),
        wait=True
    )

# ---- 8) Search (để tự test)
def search(user_id: str, query: str, top_k=5) -> List[Dict]:
    ensure_collection()
    vec = embed([query])[0]
    res = qdrant().search(
        collection_name=COLLECTION,
        query_vector=vec,
        limit=top_k,
        query_filter=qm.Filter(
            must=[qm.FieldCondition(key="user_id", match=qm.MatchValue(value=str(user_id)))]
        )
    )
    # Trả payload + score
    return [{"score": r.score, **(r.payload or {})} for r in res]
