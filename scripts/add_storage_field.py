#!/usr/bin/env python3
"""
Migration script to add 'storage' field to users collection
This field will store a list of note IDs that the user has saved to storage
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pymongo import MongoClient
from datetime import datetime

def connect_to_database():
    """Connect to MongoDB database"""
    try:
        # Try connecting to localhost (for direct connection)
        client = MongoClient('mongodb://localhost:27017/')
        db = client['notes_app']
        # Test connection
        client.admin.command('ping')
        print("✅ Connected to MongoDB at localhost:27017")
        return db
    except Exception as e:
        print(f"❌ Failed to connect to localhost: {e}")
        try:
            # Try connecting to Docker network
            client = MongoClient('mongodb://flask-web-mongo-1:27017/')
            db = client['notes_app']
            client.admin.command('ping')
            print("✅ Connected to MongoDB via Docker network")
            return db
        except Exception as e2:
            print(f"❌ Failed to connect to Docker network: {e2}")
            return None

def add_storage_field_to_users():
    """Add storage field to all users in the database"""
    db = connect_to_database()
    if db is None:
        print("❌ Could not connect to database")
        return False
    
    try:
        users_collection = db.users
        
        # Check current users
        total_users = users_collection.count_documents({})
        print(f"📊 Found {total_users} users in the database")
        
        if total_users == 0:
            print("ℹ️  No users found. Creating sample user structure...")
            return True
        
        # Find users without storage field
        users_without_storage = users_collection.count_documents({"storage": {"$exists": False}})
        print(f"📝 {users_without_storage} users need storage field")
        
        if users_without_storage == 0:
            print("✅ All users already have storage field")
            return True
        
        # Add storage field (empty list) to users who don't have it
        result = users_collection.update_many(
            {"storage": {"$exists": False}},
            {"$set": {"storage": []}}
        )
        
        print(f"✅ Updated {result.modified_count} users with storage field")
        
        # Verify the update
        updated_users = users_collection.count_documents({"storage": {"$exists": True}})
        print(f"✅ {updated_users} users now have storage field")
        
        # Show sample user structure
        sample_user = users_collection.find_one({}, {"username": 1, "email": 1, "storage": 1})
        if sample_user:
            print(f"📋 Sample user structure:")
            print(f"   ID: {sample_user['_id']}")
            print(f"   Username: {sample_user.get('username', 'N/A')}")
            print(f"   Email: {sample_user.get('email', 'N/A')}")
            print(f"   Storage: {sample_user.get('storage', [])}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error adding storage field: {e}")
        return False

def create_storage_index():
    """Create index for storage field to improve query performance"""
    db = connect_to_database()
    if db is None:
        return False
    
    try:
        users_collection = db.users
        
        # Create index on storage field
        users_collection.create_index("storage")
        print("✅ Created index on storage field")
        
        # List all indexes
        indexes = list(users_collection.list_indexes())
        print("📑 Current indexes on users collection:")
        for idx in indexes:
            print(f"   - {idx['name']}: {idx.get('key', {})}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error creating index: {e}")
        return False

def main():
    """Main migration function"""
    print("🚀 Starting storage field migration...")
    print("=" * 50)
    
    # Step 1: Add storage field to users
    print("\n📝 Step 1: Adding storage field to users...")
    if not add_storage_field_to_users():
        print("❌ Migration failed at step 1")
        return False
    
    # Step 2: Create index for better performance
    print("\n📑 Step 2: Creating storage index...")
    if not create_storage_index():
        print("⚠️  Warning: Could not create storage index (non-critical)")
    
    print("\n" + "=" * 50)
    print("✅ Storage field migration completed successfully!")
    print("\nNext steps:")
    print("1. Users can now save notes to storage")
    print("2. Saved notes will persist even if deleted from main notes")
    print("3. Only explicit removal from storage will delete them")
    
    return True

if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n⚠️  Migration interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)
