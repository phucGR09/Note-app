#!/usr/bin/env python3
"""
Script để migrate và thêm các trường mới vào collection users
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, mongo
from datetime import datetime
from bson.objectid import ObjectId

def migrate_users():
    """Thêm các trường mới vào collection users"""
    app = create_app()
    
    with app.app_context():
        print("Bắt đầu migration collection users...")
        
        # Lấy tất cả users hiện tại
        users = mongo.db.users.find({})
        count = 0
        
        for user in users:
            update_data = {}
            
            # Thêm created_at nếu chưa có
            if 'created_at' not in user:
                update_data['created_at'] = datetime.utcnow()
            
            # Thêm last_login nếu chưa có
            if 'last_login' not in user:
                update_data['last_login'] = None
            
            # Thêm last_password_change nếu chưa có
            if 'last_password_change' not in user:
                update_data['last_password_change'] = user.get('created_at', datetime.utcnow())
            
            # Thêm password_change_count nếu chưa có
            if 'password_change_count' not in user:
                update_data['password_change_count'] = 0
            
            # Thêm security_score nếu chưa có (mặc định 50%)
            if 'security_score' not in user:
                update_data['security_score'] = 50
            
            # Thêm is_2fa_enabled nếu chưa có
            if 'is_2fa_enabled' not in user:
                update_data['is_2fa_enabled'] = False
            
            # Cập nhật user nếu có trường mới
            if update_data:
                mongo.db.users.update_one(
                    {'_id': user['_id']},
                    {'$set': update_data}
                )
                count += 1
                print(f"Đã cập nhật user: {user.get('username', 'N/A')}")
        
        print(f"Migration hoàn thành! Đã cập nhật {count} users.")

def create_indexes():
    """Tạo các index cần thiết"""
    app = create_app()
    
    with app.app_context():
        print("Tạo indexes...")
        
        # Index cho users
        mongo.db.users.create_index("username")
        mongo.db.users.create_index("last_login")
        
        print("Đã tạo indexes cho collection users.")

if __name__ == "__main__":
    migrate_users()
    create_indexes()
