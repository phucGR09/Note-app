# scripts/reindex_qdrant.py
import os, sys
from pymongo import MongoClient
from app.ai.rag import ensure_collection, upsert_note

MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongo:27017/flasknote")

def main():
    client = MongoClient(MONGO_URI)
    db = client.get_default_database()
    ensure_collection()

    cnt, ok = 0, 0
    for doc in db.notes.find({}):
        cnt += 1
        try:
            ok += upsert_note(doc)
        except Exception as e:
            print("ERR", doc.get("_id"), e, file=sys.stderr)
    print(f"Done. notes={cnt}, chunks_upserted={ok}")

if __name__ == "__main__":
    main()
