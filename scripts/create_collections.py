#!/usr/bin/env python3
"""
Script để tạo collections mới: login_sessions và login_attempts
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, mongo
from datetime import datetime
from bson.objectid import ObjectId

def create_collections():
    """Tạo các collections mới và indexes"""
    app = create_app()
    
    with app.app_context():
        print("Tạo collections mới...")
        
        # Tạo collection login_sessions nếu chưa có
        if 'login_sessions' not in mongo.db.list_collection_names():
            mongo.db.create_collection('login_sessions')
            print("Đã tạo collection login_sessions")
        
        # Tạo collection login_attempts nếu chưa có  
        if 'login_attempts' not in mongo.db.list_collection_names():
            mongo.db.create_collection('login_attempts')
            print("Đã tạo collection login_attempts")
        
        create_indexes()

def create_indexes():
    """Tạo indexes cho collections mới"""
    print("Tạo indexes...")
    
    # Indexes cho login_sessions
    mongo.db.login_sessions.create_index("user_id")
    mongo.db.login_sessions.create_index("login_time")
    mongo.db.login_sessions.create_index("is_active")
    mongo.db.login_sessions.create_index([("user_id", 1), ("login_time", -1)])
    
    # Indexes cho login_attempts
    mongo.db.login_attempts.create_index("user_id")
    mongo.db.login_attempts.create_index("attempt_time")
    mongo.db.login_attempts.create_index("is_successful")
    mongo.db.login_attempts.create_index([("user_id", 1), ("attempt_time", -1)])
    
    print("Đã tạo indexes cho collections mới")

def insert_sample_data():
    """Chèn dữ liệu mẫu để test (tùy chọn)"""
    print("Chèn dữ liệu mẫu...")
    
    # Lấy user đầu tiên để làm mẫu
    sample_user = mongo.db.users.find_one()
    if not sample_user:
        print("Không có user nào để tạo dữ liệu mẫu")
        return
    
    user_id = sample_user['_id']
    now = datetime.utcnow()
    
    # Sample login sessions
    sample_sessions = [
        {
            "user_id": user_id,
            "ip_address": "127.0.0.1",
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "device_type": "Desktop",
            "login_time": now,
            "logout_time": None,
            "session_duration": None,
            "is_active": True
        }
    ]
    
    # Sample login attempts
    sample_attempts = [
        {
            "user_id": user_id,
            "ip_address": "127.0.0.1",
            "attempt_time": now,
            "is_successful": True,
            "failure_reason": None
        }
    ]
    
    # Insert sample data nếu collections trống
    if mongo.db.login_sessions.count_documents({}) == 0:
        mongo.db.login_sessions.insert_many(sample_sessions)
        print("Đã chèn dữ liệu mẫu login_sessions")
    
    if mongo.db.login_attempts.count_documents({}) == 0:
        mongo.db.login_attempts.insert_many(sample_attempts)
        print("Đã chèn dữ liệu mẫu login_attempts")

if __name__ == "__main__":
    create_collections()
    
    # Tùy chọn: thêm dữ liệu mẫu
    choice = input("Bạn có muốn thêm dữ liệu mẫu không? (y/n): ")
    if choice.lower() == 'y':
        with create_app().app_context():
            insert_sample_data()
