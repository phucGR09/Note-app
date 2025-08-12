#!/usr/bin/env python3
"""
Script to create sample user for testing storage functionality
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pymongo import MongoClient
from datetime import datetime
import hashlib

def connect_to_database():
    """Connect to MongoDB database"""
    try:
        client = MongoClient('mongodb://localhost:27017/')
        db = client['notes_app']
        client.admin.command('ping')
        print("✅ Connected to MongoDB at localhost:27017")
        return db
    except Exception as e:
        print(f"❌ Failed to connect to database: {e}")
        return None

def create_sample_user():
    """Create a sample user for testing"""
    db = connect_to_database()
    if db is None:
        return False
    
    try:
        users_collection = db.users
        
        # Check if user already exists
        existing_user = users_collection.find_one({"username": "testuser"})
        if existing_user:
            print("ℹ️  Sample user already exists")
            # Check if it has storage field
            if "storage" not in existing_user:
                users_collection.update_one(
                    {"_id": existing_user["_id"]},
                    {"$set": {"storage": []}}
                )
                print("✅ Added storage field to existing user")
            else:
                print(f"✅ User already has storage: {existing_user['storage']}")
            return True
        
        # Create password hash (simple for testing)
        password_hash = hashlib.sha256("testpassword123".encode()).hexdigest()
        
        # Create sample user
        sample_user = {
            "username": "testuser",
            "email": "test@example.com",
            "password_hash": password_hash,
            "created_at": datetime.now(),
            "storage": [],  # Empty storage initially
            "profile": {
                "display_name": "Test User",
                "bio": "This is a test user for storage functionality"
            }
        }
        
        result = users_collection.insert_one(sample_user)
        print(f"✅ Created sample user with ID: {result.inserted_id}")
        
        # Verify the user was created correctly
        created_user = users_collection.find_one({"_id": result.inserted_id})
        print(f"📋 User details:")
        print(f"   Username: {created_user['username']}")
        print(f"   Email: {created_user['email']}")
        print(f"   Storage: {created_user['storage']}")
        print(f"   Created: {created_user['created_at']}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error creating sample user: {e}")
        return False

def create_sample_notes():
    """Create some sample notes for testing storage functionality"""
    db = connect_to_database()
    if db is None:
        return False
    
    try:
        notes_collection = db.notes
        users_collection = db.users
        
        # Get the sample user
        user = users_collection.find_one({"username": "testuser"})
        if not user:
            print("❌ Sample user not found")
            return False
        
        user_id = user["_id"]
        
        # Check if sample notes already exist
        existing_notes = notes_collection.count_documents({"user_id": user_id})
        if existing_notes > 0:
            print(f"ℹ️  User already has {existing_notes} notes")
            return True
        
        # Create sample notes
        sample_notes = [
            {
                "title": "Important Meeting Notes",
                "content": "Discussion about project timeline and milestones. Key decisions made...",
                "category": "work",
                "color": "#fed7aa",
                "user_id": user_id,
                "created_at": datetime.now(),
                "view_count": 5,
                "is_deleted": False
            },
            {
                "title": "Shopping List",
                "content": "Milk, Bread, Eggs, Chicken, Vegetables, Fruits...",
                "category": "shopping",
                "color": "#bbf7d0",
                "user_id": user_id,
                "created_at": datetime.now(),
                "view_count": 2,
                "is_deleted": False
            },
            {
                "title": "Study Notes - Python",
                "content": "Flask framework basics, MongoDB integration, REST API design...",
                "category": "study",
                "color": "#bae6fd",
                "user_id": user_id,
                "created_at": datetime.now(),
                "view_count": 8,
                "is_deleted": False
            }
        ]
        
        result = notes_collection.insert_many(sample_notes)
        print(f"✅ Created {len(result.inserted_ids)} sample notes")
        
        # Show the notes
        for i, note_id in enumerate(result.inserted_ids):
            note = notes_collection.find_one({"_id": note_id})
            print(f"   📝 Note {i+1}: {note['title']} ({note['category']})")
        
        return True
        
    except Exception as e:
        print(f"❌ Error creating sample notes: {e}")
        return False

def main():
    """Main function"""
    print("🚀 Setting up test data for storage functionality...")
    print("=" * 60)
    
    # Create sample user
    print("\n👤 Step 1: Creating sample user...")
    if not create_sample_user():
        print("❌ Failed to create sample user")
        return False
    
    # Create sample notes
    print("\n📝 Step 2: Creating sample notes...")
    if not create_sample_notes():
        print("❌ Failed to create sample notes")
        return False
    
    print("\n" + "=" * 60)
    print("✅ Test data setup completed successfully!")
    print("\nYou can now:")
    print("1. Login with username: testuser, password: testpassword123")
    print("2. View the sample notes on the home page")
    print("3. Test adding notes to storage")
    print("4. Test removing notes from storage")
    print("5. Test that storage notes persist when main notes are deleted")
    
    return True

if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n⚠️  Setup interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)
