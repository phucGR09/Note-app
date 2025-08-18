# Tạo file debug_session.py
import os
import sys
sys.path.append('.')

from flask import Flask, session
import redis

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'dev-secret')

# Connect tới Redis để xem session data
r = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)

print("🔍 === DEBUG SESSION DATA ===")

# Xem tất cả session keys
session_keys = r.keys('session:*')
print(f"\n🔑 Session keys found: {len(session_keys)}")

for key in session_keys[:5]:  # Chỉ xem 5 sessions đầu
    session_data = r.get(key)
    print(f"📱 {key}: {session_data}")