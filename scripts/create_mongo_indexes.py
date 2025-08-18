from pymongo import MongoClient
import os

def create_indexes():
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongo:27017/flasknote")
    client = MongoClient(MONGO_URI)
    db = client.get_default_database()
    
    # Tạo text index cho title và content
    try:
        db.notes.create_index([
            ("title", "text"), 
            ("content", "text")
        ])
        print("✅ Text index created successfully")
    except Exception as e:
        print(f"❌ Error creating index: {e}")
    
    # Kiểm tra indexes đã tạo
    indexes = list(db.notes.list_indexes())
    for idx in indexes:
        print(f"Index: {idx['name']} -> {idx.get('key', {})}")

if __name__ == "__main__":
    create_indexes()