from pymongo import MongoClient

# Connect to MongoDB
client = MongoClient("mongodb://localhost:27017/flasknote")
db = client.flasknote

# Default colors
colors = ["#fef9c3", "#bbf7d0", "#bae6fd", "#fbcfe8", "#fed7aa", "#ddd6fe"]

# Update notes without color
notes = list(db.notes.find({"color": {"$exists": False}}))
print(f"Found {len(notes)} notes without color")

for i, note in enumerate(notes):
    color = colors[i % len(colors)]
    result = db.notes.update_one(
        {"_id": note["_id"]},
        {"$set": {"color": color}}
    )
    print(f"Updated note {note['_id']} with color {color}")

print("Migration completed!")
client.close()
