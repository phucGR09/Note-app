"""
Script to migrate database when running from localhost (outside Docker)
"""

import sys
import os
from datetime import datetime

# Add parent directory to path so we can import app modules
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from pymongo import MongoClient
from bson.objectid import ObjectId

# Connect directly to localhost instead of Docker container name
MONGO_URI = "mongodb://localhost:27017/flasknote"

def migrate_users():
    """Add new fields to users collection"""
    try:
        client = MongoClient(MONGO_URI)
        db = client.flasknote
        
        # Test connection
        client.admin.command('ismaster')
        print("✅ Connected to MongoDB successfully")
        
        # Update users collection - add new fields
        result = db.users.update_many(
            {},  # All users
            {
                "$set": {
                    "password_change_count": 0,
                    "security_score": 50,
                    "is_2fa_enabled": False
                },
                "$setOnInsert": {
                    "created_at": datetime.utcnow(),
                    "last_login": None,
                    "last_password_change": datetime.utcnow()
                }
            },
            upsert=False
        )
        
        print(f"✅ Updated {result.modified_count} users with new fields")
        
        # Create new collections if they don't exist
        collections = db.list_collection_names()
        
        if "login_sessions" not in collections:
            db.create_collection("login_sessions")
            print("✅ Created login_sessions collection")
        
        if "login_attempts" not in collections:
            db.create_collection("login_attempts")
            print("✅ Created login_attempts collection")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        return False

def create_indexes():
    """Create indexes for better performance"""
    try:
        client = MongoClient(MONGO_URI)
        db = client.flasknote
        
        # Indexes for login_sessions
        db.login_sessions.create_index([("user_id", 1), ("login_time", -1)])
        db.login_sessions.create_index([("is_active", 1)])
        print("✅ Created indexes for login_sessions")
        
        # Indexes for login_attempts
        db.login_attempts.create_index([("user_id", 1), ("attempt_time", -1)])
        db.login_attempts.create_index([("ip_address", 1), ("attempt_time", -1)])
        print("✅ Created indexes for login_attempts")
        
        # Indexes for notes (if not exists)
        db.notes.create_index([("user_id", 1), ("created_at", -1)])
        db.notes.create_index([("user_id", 1), ("category", 1)])
        print("✅ Created indexes for notes")
        
        # Indexes for users
        db.users.create_index([("username", 1)], unique=True)
        db.users.create_index([("last_login", -1)])
        print("✅ Created indexes for users")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ Index creation failed: {e}")
        return False

def verify_migration():
    """Verify the migration was successful"""
    try:
        client = MongoClient(MONGO_URI)
        db = client.flasknote
        
        # Check if users have new fields
        user = db.users.find_one()
        if user:
            required_fields = ["password_change_count", "security_score", "is_2fa_enabled"]
            missing_fields = [field for field in required_fields if field not in user]
            
            if missing_fields:
                print(f"❌ Missing fields in users: {missing_fields}")
                return False
            else:
                print("✅ All required fields present in users collection")
        
        # Check collections exist
        collections = db.list_collection_names()
        required_collections = ["users", "notes", "login_sessions", "login_attempts"]
        
        for collection in required_collections:
            if collection in collections:
                print(f"✅ Collection '{collection}' exists")
            else:
                print(f"❌ Collection '{collection}' missing")
                return False
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ Verification failed: {e}")
        return False

if __name__ == "__main__":
    print("🚀 Starting database migration...")
    print("=" * 50)
    
    # Run migration
    if migrate_users():
        print("\n📊 Creating indexes...")
        if create_indexes():
            print("\n🔍 Verifying migration...")
            if verify_migration():
                print("\n" + "=" * 50)
                print("🎉 Migration completed successfully!")
            else:
                print("\n❌ Migration verification failed!")
                sys.exit(1)
        else:
            print("\n❌ Index creation failed!")
            sys.exit(1)
    else:
        print("\n❌ Migration failed!")
        sys.exit(1)
