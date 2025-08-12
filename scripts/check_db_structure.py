"""
Script to check database structure after migration
"""

import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from pymongo import MongoClient

MONGO_URI = "mongodb://localhost:27017/flasknote"

def check_users():
    """Check users collection structure"""
    client = MongoClient(MONGO_URI)
    db = client.flasknote
    
    print("👥 USERS COLLECTION:")
    print("-" * 30)
    
    # Get sample user
    user = db.users.find_one()
    if user:
        print(f"Sample user fields:")
        for key, value in user.items():
            if key == 'password':
                print(f"  {key}: [HIDDEN]")
            else:
                print(f"  {key}: {value}")
    
    print(f"Total users: {db.users.count_documents({})}")
    client.close()

def check_collections():
    """Check all collections"""
    client = MongoClient(MONGO_URI)
    db = client.flasknote
    
    print("\n📂 ALL COLLECTIONS:")
    print("-" * 30)
    
    collections = db.list_collection_names()
    for collection in collections:
        count = db[collection].count_documents({})
        print(f"  {collection}: {count} documents")
    
    client.close()

def check_indexes():
    """Check indexes"""
    client = MongoClient(MONGO_URI)
    db = client.flasknote
    
    print("\n🗂️  INDEXES:")
    print("-" * 30)
    
    collections = ['users', 'notes', 'login_sessions', 'login_attempts']
    for collection_name in collections:
        if collection_name in db.list_collection_names():
            indexes = db[collection_name].list_indexes()
            print(f"\n{collection_name}:")
            for index in indexes:
                print(f"  - {index['name']}: {index.get('key', {})}")
    
    client.close()

if __name__ == "__main__":
    print("🔍 DATABASE STRUCTURE CHECK")
    print("=" * 50)
    
    check_users()
    check_collections() 
    check_indexes()
    
    print("\n" + "=" * 50)
    print("✅ Database check completed!")
