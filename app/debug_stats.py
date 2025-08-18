import os
import sys
sys.path.append('.')

# Import app đúng cách
from app import create_app, mongo

print("🔍 === TESTING TOOL_STATS WITH PROPER APP CONTEXT ===")

# Tạo app với full configuration
app = create_app()

with app.app_context():
    # Test direct MongoDB access
    try:
        count = mongo.db.notes.count_documents({
            "user_id": "689d7d009518c8c0eb0b51e2",
            "$or": [
                {"is_deleted": {"$exists": False}},
                {"is_deleted": False}
            ]
        })
        print(f"✅ Direct mongo.db access works: {count} notes")
        
        # Test tool_stats với proper context
        from app.ai.tools import tool_stats
        result = tool_stats("689d7d009518c8c0eb0b51e2", "notes.count_total", {})
        print(f"✅ tool_stats result: {result}")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()