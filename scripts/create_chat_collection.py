#!/usr/bin/env python3
"""
Script để tạo collection chat_messages trong MongoDB
"""
import sys
sys.path.insert(0, '.')

from app import create_app
from pymongo import ASCENDING, DESCENDING
from datetime import datetime

def create_chat_collection():
    app = create_app()
    
    with app.app_context():
        from app import mongo
        db = mongo.db
        
        # Tạo collection chat_messages
        collection_name = "chat_messages"
        
        if collection_name not in db.list_collection_names():
            db.create_collection(collection_name)
            print(f"✅ Created collection: {collection_name}")
        else:
            print(f"📋 Collection {collection_name} already exists")
        
        # Tạo indexes
        chat_collection = db[collection_name]
        
        # Index cho user_id và timestamp
        chat_collection.create_index([("user_id", ASCENDING), ("timestamp", DESCENDING)])
        print("✅ Created index: user_id + timestamp")
        
        # Index cho session_id
        chat_collection.create_index([("session_id", ASCENDING)])
        print("✅ Created index: session_id")
        
        # Tạo sample data structure
        sample_doc = {
            "user_id": "sample_user_id",
            "session_id": "sample_session_id", 
            "message_type": "user",  # "user" hoặc "assistant"
            "content": "Sample message",
            "timestamp": datetime.utcnow(),
            "metadata": {
                "intent": "stats",  # stats, rag, help
                "processing_time": 1.2,  # seconds
                "model_used": "ollama"
            }
        }
        
        print("\n📊 Sample document structure:")
        for key, value in sample_doc.items():
            print(f"  {key}: {type(value).__name__} - {value}")
        
        print(f"\n🎯 Collection {collection_name} is ready!")

if __name__ == "__main__":
    create_chat_collection()
