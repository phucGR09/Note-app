# scripts/check_sync.py
import os
import requests
from pymongo import MongoClient
from qdrant_client import QdrantClient

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/flasknote")
QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION_NAME = "notes_dev"

def check_sync():
    # 1. Kết nối MongoDB
    mongo_client = MongoClient(MONGO_URI)
    db = mongo_client.get_default_database()
    
    # 2. Kết nối Qdrant
    qdrant_client = QdrantClient(url=QDRANT_URL)
    
    # 3. Đếm notes trong MongoDB
    mongo_notes = list(db.notes.find({"$or": [{"is_deleted": {"$exists": False}}, {"is_deleted": False}]}))
    print(f"📊 MongoDB: {len(mongo_notes)} notes")
    
    # 4. Lấy thông tin collection từ Qdrant
    try:
        collection_info = qdrant_client.get_collection(COLLECTION_NAME)
        points_count = collection_info.points_count
        print(f"🔍 Qdrant: {points_count} points (chunks)")
        
        # 5. Kiểm tra từng note có trong Qdrant không
        print("\n📝 Chi tiết notes:")
        for note in mongo_notes[-5:]:  # Chỉ check 5 note mới nhất
            note_id = str(note["_id"])
            
            # Search points với note_id này
            search_result = qdrant_client.scroll(
                collection_name=COLLECTION_NAME,
                scroll_filter={
                    "must": [{"key": "note_id", "match": {"value": note_id}}]
                },
                limit=10
            )
            
            chunks_count = len(search_result[0])
            print(f"  • {note['title'][:30]:30} → {chunks_count} chunks")
            
    except Exception as e:
        print(f"❌ Qdrant error: {e}")
    
    print(f"\n✅ Sync check completed!")

if __name__ == "__main__":
    check_sync()
