#!/usr/bin/env python3
import sys
import os
sys.path.insert(0, '.')

# Mock Flask app context
from flask import Flask
app = Flask(__name__)
app.config['MONGO_URI'] = 'mongodb://localhost:27017/notes_app'

with app.app_context():
    from app import create_app, mongo
    from app.ai.tools import tool_stats
    
    # Test với user_id thật
    result = tool_stats('676e86f6e1404b0dbe088a48', 'notes.count_total')
    print('📊 Result:', result)
    print('✅ Message:', result.get('message', 'MISSING'))
    print('📦 Data:', result.get('data', 'MISSING'))
    print('🔧 Has message field?', 'message' in result)
