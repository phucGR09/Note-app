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

def hybrid_retrieve(user_id: str, query: str, top_k=8, use_bm25=True, alpha=0.7):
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
    # lấy top 5 đoạn ngắn gọn
    ctx = []
    cites = []
    for i, c in enumerate(contexts[:5], start=1):
        ctx.append(f"[{i}] (note_id={c['note_id']}, title={c.get('title','')}, score={c.get('score',0):.2f})\n{c['text']}")
        cites.append({"idx": i, "note_id": c["note_id"], "title": c.get("title")})
    ctx_block = "\n\n".join(ctx)

    system = (
      "Bạn là trợ lý tìm kiếm nội dung trong các ghi chú của người dùng. "
      "Chỉ trả lời dựa trên phần 'Ngữ cảnh'. Nếu không chắc chắn, nói 'Không tìm thấy trong ghi chú'."
    )
    prompt = f"""{system}Ngữ cảnh:
        {ctx_block}

        Câu hỏi: "{user_question}"

        Yêu cầu:
        - Trả lời bằng tiếng Việt, ngắn gọn, chính xác.
        - Chỉ dựa trên Ngữ cảnh.
        - Liệt kê nguồn theo định dạng [1], [2] ở cuối câu trả lời.
        """
    return prompt, cites

def call_ollama(prompt: str, model="phi3:instruct", temperature=0.2, max_tokens=512, timeout=120):
    url = f"{OLLAMA_HOST}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": temperature, "top_p": 0.9, "max_tokens": max_tokens}
    }
    r = requests.post(url, json=payload, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    return j.get("response", "").strip()

def rag_answer(user_id: str, question: str, top_k=6, min_conf=0.35):
    cands = hybrid_retrieve(user_id, question, top_k=top_k, use_bm25=True, alpha=0.7)
    if not cands or max([c["score"] for c in cands]) < min_conf:
        return {"answer": "Xin lỗi, mình không tìm thấy thông tin phù hợp trong ghi chú của bạn.", "citations": []}

    prompt, cites = compose_prompt(question, cands)
    ans = call_ollama(prompt)
    return {"answer": ans, "citations": cites}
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
