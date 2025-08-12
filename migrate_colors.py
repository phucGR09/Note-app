import sys
import os

# Add parent directory to Python path
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

try:
    from pymongo import MongoClient
    
    # Connect to MongoDB
    client = MongoClient("mongodb://localhost:27017/flasknote")
    db = client.flasknote
    
    # Default colors
    colors = ["#fef9c3", "#bbf7d0", "#bae6fd", "#fbcfe8", "#fed7aa", "#ddd6fe"]
    
    # Update notes without color
    notes = list(db.notes.find({"color": {"$exists": False}}))
    print(f"Found {len(notes)} notes without color")
    
    updated_count = 0
    for i, note in enumerate(notes):
        color = colors[i % len(colors)]
        result = db.notes.update_one(
            {"_id": note["_id"]},
            {"$set": {"color": color}}
        )
        if result.modified_count > 0:
            updated_count += 1
            print(f"Updated note '{note.get('title', 'Untitled')}' with color {color}")
    
    print(f"\nSuccess! Updated {updated_count} notes with colors")
    
    # Verify results
    total_notes = db.notes.count_documents({})
    notes_with_color = db.notes.count_documents({"color": {"$exists": True}})
    print(f"Total notes: {total_notes}")
    print(f"Notes with color: {notes_with_color}")
    
    if total_notes == notes_with_color:
        print("✅ All notes now have colors!")
    else:
        print(f"⚠️  Still missing colors in {total_notes - notes_with_color} notes")
    
    client.close()
    
except Exception as e:
    print(f"Error: {e}")
    sys.exit(1)
