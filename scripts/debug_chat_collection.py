#!/usr/bin/env python3
"""
Test script để debug chat collection creation
"""
import sys
import os
sys.path.insert(0, '.')

print('🔍 DEBUGGING CHAT COLLECTION CREATION')
print(f'Python path: {sys.path[0]}')
print(f'Working directory: {os.getcwd()}')
print('=' * 50)

try:
    print('Step 1: Importing app...')
    from app import create_app
    print('✅ Import successful')
    
    print('Step 2: Creating app instance...')
    app = create_app()
    print('✅ App created')
    
    print('Step 3: Testing app context...')
    with app.app_context():
        from app import mongo
        print(f'✅ Mongo imported: {type(mongo)}')
        print(f'✅ Database: {mongo.db}')
        
        # Test connection
        print('Step 4: Testing MongoDB connection...')
        collections = mongo.db.list_collection_names()
        print(f'✅ Existing collections: {collections}')
        
        print('Step 5: Creating chat_messages collection...')
        if 'chat_messages' not in collections:
            mongo.db.create_collection('chat_messages')
            print('✅ Created chat_messages collection')
        else:
            print('📋 chat_messages already exists')
            
        # Create indexes
        print('Step 6: Creating indexes...')
        from pymongo import ASCENDING, DESCENDING
        chat_collection = mongo.db.chat_messages
        
        # Index cho user_id và timestamp
        chat_collection.create_index([("user_id", ASCENDING), ("timestamp", DESCENDING)])
        print("✅ Created index: user_id + timestamp")
        
        # Index cho session_id
        chat_collection.create_index([("session_id", ASCENDING)])
        print("✅ Created index: session_id")
        
        print('🎉 ALL STEPS COMPLETED SUCCESSFULLY!')
            
except Exception as e:
    print(f'❌ Error at runtime: {e}')
    print('📋 Full traceback:')
    import traceback
    traceback.print_exc()
