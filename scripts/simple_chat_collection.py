#!/usr/bin/env python3
"""
Simple script để tạo chat collection - không cần Redis session
"""
import sys
import os
sys.path.insert(0, '.')

print('🔍 SIMPLE CHAT COLLECTION CREATION')
print(f'Working directory: {os.getcwd()}')
print('=' * 50)

try:
    print('Step 1: Import libraries...')
    from flask import Flask
    from flask_pymongo import PyMongo
    from pymongo import ASCENDING, DESCENDING
    from datetime import datetime
    print('✅ Libraries imported')
    
    print('Step 2: Create simple Flask app...')
    app = Flask(__name__)
    
    # Cấu hình MongoDB đơn giản
    app.config['MONGO_URI'] = 'mongodb://localhost:27017/flasknote'
    print('✅ App configured')
    
    print('Step 3: Initialize MongoDB...')
    mongo = PyMongo(app)
    print('✅ MongoDB initialized')
    
    print('Step 4: Test connection with app context...')
    with app.app_context():
        print('✅ App context entered')
        
        # Test connection
        collections = mongo.db.list_collection_names()
        print(f'✅ Existing collections: {collections}')
        
        # Tạo collection chat_messages
        collection_name = "chat_messages"
        if collection_name not in collections:
            mongo.db.create_collection(collection_name)
            print(f'✅ Created collection: {collection_name}')
        else:
            print(f'📋 Collection {collection_name} already exists')
        
        # Tạo indexes
        print('Step 5: Creating indexes...')
        chat_collection = mongo.db[collection_name]
        
        # Index cho user_id và timestamp
        result1 = chat_collection.create_index([("user_id", ASCENDING), ("timestamp", DESCENDING)])
        print(f"✅ Created index: user_id + timestamp -> {result1}")
        
        # Index cho session_id
        result2 = chat_collection.create_index([("session_id", ASCENDING)])
        print(f"✅ Created index: session_id -> {result2}")
        
        # Insert sample document để test
        print('Step 6: Testing with sample document...')
        sample_doc = {
            "user_id": "test_user_123",
            "session_id": "test_session_456", 
            "message_type": "user",
            "content": "Test message for collection validation",
            "timestamp": datetime.utcnow(),
            "metadata": {
                "intent": "test",
                "processing_time": 0.1,
                "model_used": "test_model"
            }
        }
        
        # Insert và xóa sample
        result = chat_collection.insert_one(sample_doc)
        print(f"✅ Sample document inserted with ID: {result.inserted_id}")
        
        chat_collection.delete_one({"_id": result.inserted_id})
        print("✅ Sample document removed")
        
        print('\n🎉 CHAT COLLECTION SETUP COMPLETED SUCCESSFULLY!')
        print(f'📊 Collection: {collection_name}')
        print(f'📊 Indexes: user_id+timestamp, session_id')
        print(f'📊 Database: flasknote')
            
except Exception as e:
    print(f'❌ Error: {e}')
    print('\n📋 Full traceback:')
    import traceback
    traceback.print_exc()
    
    print('\n🔧 Possible solutions:')
    print('1. Make sure MongoDB is running on localhost:27017')
    print('2. Check if virtual environment is activated')
    print('3. Verify flask_pymongo is installed')
    print('4. Try: docker-compose up -d mongo')
