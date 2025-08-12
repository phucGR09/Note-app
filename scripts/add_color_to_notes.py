"""
Script to add color field to notes collection
"""

import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from pymongo import MongoClient

MONGO_URI = "mongodb://localhost:27017/flasknote"

# Default color palette
DEFAULT_COLORS = [
    "#fef9c3",  # yellow
    "#bbf7d0",  # green  
    "#bae6fd",  # blue
    "#fbcfe8",  # pink
    "#fed7aa",  # orange
    "#ddd6fe"   # purple
]

def add_color_to_notes():
    """Add color field to all existing notes"""
    try:
        client = MongoClient(MONGO_URI)
        db = client.flasknote
        
        # Test connection
        client.admin.command('ismaster')
        print("✅ Connected to MongoDB successfully")
        
        # Count notes without color field
        notes_without_color = db.notes.count_documents({"color": {"$exists": False}})
        print(f"📝 Found {notes_without_color} notes without color field")
        
        if notes_without_color == 0:
            print("✅ All notes already have color field")
            client.close()
            return True
        
        # Get all notes without color and assign default color
        notes = list(db.notes.find({"color": {"$exists": False}}))
        
        updated_count = 0
        for i, note in enumerate(notes):
            # Assign color in a cycle
            color = DEFAULT_COLORS[i % len(DEFAULT_COLORS)]
            
            result = db.notes.update_one(
                {"_id": note["_id"]},
                {"$set": {"color": color}}
            )
            
            if result.modified_count > 0:
                updated_count += 1
        
        print(f"✅ Updated {updated_count} notes with color field")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        return False

def verify_color_migration():
    """Verify all notes have color field"""
    try:
        client = MongoClient(MONGO_URI)
        db = client.flasknote
        
        total_notes = db.notes.count_documents({})
        notes_with_color = db.notes.count_documents({"color": {"$exists": True}})
        
        print(f"📊 Total notes: {total_notes}")
        print(f"📊 Notes with color: {notes_with_color}")
        
        if total_notes == notes_with_color:
            print("✅ All notes have color field")
            
            # Show color distribution
            color_stats = db.notes.aggregate([
                {"$group": {"_id": "$color", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}}
            ])
            
            print("\n🎨 Color distribution:")
            for stat in color_stats:
                print(f"  {stat['_id']}: {stat['count']} notes")
            
            client.close()
            return True
        else:
            print(f"❌ Missing color in {total_notes - notes_with_color} notes")
            client.close()
            return False
            
    except Exception as e:
        print(f"❌ Verification failed: {e}")
        return False

if __name__ == "__main__":
    print("🎨 Adding color field to notes...")
    print("=" * 50)
    
    try:
        if add_color_to_notes():
            print("\n🔍 Verifying migration...")
            if verify_color_migration():
                print("\n" + "=" * 50)
                print("🎉 Color migration completed successfully!")
            else:
                print("\n❌ Color migration verification failed!")
                sys.exit(1)
        else:
            print("\n❌ Color migration failed!")
            sys.exit(1)
    except Exception as e:
        print(f"❌ Script error: {e}")
        sys.exit(1)
