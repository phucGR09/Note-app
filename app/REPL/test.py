import os
import sys
# Thêm path để import app modules
sys.path.append('/app')

from qdrant_client import QdrantClient

# Test Qdrant connection trước
try:
    client = QdrantClient(url="http://qdrant:6333")
    collections = client.get_collections()
    print("✅ Qdrant connected! Collections:", [c.name for c in collections.collections])
except Exception as e:
    print("❌ Qdrant connection failed:", e)
    exit(1)

# Sau đó mới test RAG
from app.ai.rag import ensure_collection, upsert_note, search

try:
    ensure_collection()
    print("✅ Collection ensured")
    
    note = {
        "_id": "N1", 
        "user_id": "U1",
        "title": "Mua rau cuối tuần",
        "content": "Danh sách: xà lách, cà chua, ớt chuông...",
        "category": "shopping"
    }
    
    result = upsert_note(note)
    print("✅ Upsert result:", result)
    
    search_results = search("U1", "cà chua nên mua loại nào", top_k=3)
    print("✅ Search results:", search_results)
    
except Exception as e:
    print("❌ RAG test failed:", e)