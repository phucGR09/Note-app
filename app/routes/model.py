"""
Routes cho Model Hub - Chat system và AI features
"""
from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for
from app.utils.auth import login_required
from app import mongo
from datetime import datetime, timezone
from bson import ObjectId
import uuid

model_bp = Blueprint('model', __name__)

@model_bp.route('/model')
@login_required
def model_hub():
    """Trang chính Model Hub với 3 cards chức năng"""
    return render_template('model_hub.html')

@model_bp.route('/model/chat')
@login_required
def chat_interface():
    """Trang chat interface với sidebar và chatbox"""
    # Session key is 'user' from auth.py
    user_id = session.get('user')
    
    print(f"🔍 DEBUG chat_interface: user_id from session = {user_id}")
    print(f"🔍 DEBUG chat_interface: full session = {dict(session)}")
    
    if not user_id:
        print("❌ DEBUG chat_interface: No user_id, redirecting to login")
        return redirect(url_for('auth.login'))
    
    # Lấy lịch sử chat của user
    try:
        chat_history = list(mongo.db.chat_messages.find({
            "user_id": user_id
        }).sort("timestamp", 1))
        
        print(f"🔍 DEBUG chat_interface: Found {len(chat_history)} messages for user {user_id}")
        
        # Debug: show first few messages
        for i, msg in enumerate(chat_history[:3]):
            print(f"  Message {i+1}: {msg.get('content', '')[:50]}... (session: {msg.get('session_id', 'none')})")
            
    except Exception as e:
        print(f"❌ DEBUG chat_interface: Database error = {e}")
        chat_history = []
    
    print(f"🔍 DEBUG chat_interface: Found {len(chat_history)} messages for user {user_id}")
    
    # Convert ObjectId thành string cho JSON
    for msg in chat_history:
        msg['_id'] = str(msg['_id'])
        if isinstance(msg.get('user_id'), ObjectId):
            msg['user_id'] = str(msg['user_id'])
    
    return render_template('chat_interface.html', chat_history=chat_history)

@model_bp.route('/api/debug/session')
@login_required  
def debug_session():
    """Debug session data"""
    return jsonify({
        'session_data': dict(session),
        'user_key': session.get('user'),
        'user_id_key': session.get('user_id'),
        'all_keys': list(session.keys()),
        'cookies': dict(request.cookies)
    })

@model_bp.route('/api/chat', methods=['POST'])
@login_required
def chat_api():
    """API endpoint để xử lý chat messages"""
    print("🚀 DEBUG: chat_api function called!")
    print(f"🚀 DEBUG: Request method = {request.method}")
    print(f"🚀 DEBUG: Request path = {request.path}")
    print(f"🚀 DEBUG: Request headers = {dict(request.headers)}")
    
    try:
        # Session key is 'user' from auth.py
        user_id = session.get('user')
        
        print(f"🔍 DEBUG chat_api: user_id from session = {user_id}")
        print(f"🔍 DEBUG chat_api: full session = {dict(session)}")
        
        if not user_id:
            print("❌ DEBUG chat_api: No user_id found in session")
            return jsonify({
                'success': False,
                'error': 'User chưa đăng nhập hoặc session hết hạn',
                'session_debug': dict(session)
            }), 401
        
        data = request.get_json()
        if not data:
            print("❌ DEBUG chat_api: No JSON data received")
            return jsonify({'success': False, 'error': 'Request body trống hoặc không hợp lệ'}), 400
            
        user_message = data.get('message', '').strip()
        session_id = data.get('session_id')
        
        print(f"🔍 DEBUG chat_api: Received message = '{user_message}'")
        print(f"🔍 DEBUG chat_api: Received session_id = {session_id}")
        
        if not user_message:
            print("❌ DEBUG chat_api: Empty message")
            return jsonify({'success': False, 'error': 'Message không được để trống'}), 400

        # Tạo session_id cho cuộc trò chuyện
        if not session_id:  # Handle None, null, empty string
            session_id = str(uuid.uuid4())
            print(f"🔍 DEBUG chat_api: Generated new session_id = {session_id}")

        timestamp = datetime.utcnow()
        
        # Lưu message của user
        user_msg_doc = {
            "user_id": user_id,
            "session_id": session_id,
            "message_type": "user",
            "content": user_message,
            "timestamp": timestamp,
            "metadata": {}
        }
        
        print(f"🔍 DEBUG chat_api: Saving user message = {user_msg_doc}")
        
        try:
            user_result = mongo.db.chat_messages.insert_one(user_msg_doc)
            print(f"✅ DEBUG chat_api: User message saved with _id = {user_result.inserted_id}")
        except Exception as db_error:
            print(f"❌ DEBUG chat_api: Database save error = {db_error}")
            return jsonify({'success': False, 'error': f'Database error: {str(db_error)}'}), 500
        
        # Gọi AI orchestrator để xử lý
        from app.ai.orchestrator import route_request

        print(f"🔍 DEBUG chat_api: Calling route_request with user_id={user_id}, message='{user_message}'")
        
        try:
            start_time = datetime.now(timezone.utc)
            ai_response = route_request(user_id, user_message)
            processing_time = (datetime.now(timezone.utc) - start_time).total_seconds()
            
            print(f"✅ DEBUG chat_api: AI response = {ai_response}")
        except Exception as ai_error:
            print(f"❌ DEBUG chat_api: AI processing error = {ai_error}")
            import traceback
            traceback.print_exc()
            ai_response = {
                'answer': f'Xin lỗi, có lỗi xảy ra khi xử lý: {str(ai_error)}',
                'intent': 'error'
            }
            processing_time = 0
        
        # Map orchestrator response fields
        ai_message = ai_response.get('answer') or ai_response.get('message', 'Xin lỗi, có lỗi xảy ra.')
        
        # Handle error cases
        if 'error' in ai_response:
            ai_message = f"Lỗi: {ai_response['error']}"

        # Lưu response của AI
        ai_msg_doc = {
            "user_id": user_id,
            "session_id": session_id,
            "message_type": "assistant",
            "content": ai_message,
            "timestamp": datetime.utcnow(),
            "metadata": {
                "intent": ai_response.get('intent', 'unknown'),
                "processing_time": processing_time,
                "model_used": "ollama",
                "data": ai_response.get('data', {}),
                "debug": ai_response.get('debug_result', {})
            }
        }
        
        print(f"🔍 DEBUG chat_api: Saving AI message = {ai_msg_doc}")
        
        try:
            ai_result = mongo.db.chat_messages.insert_one(ai_msg_doc)
            print(f"✅ DEBUG chat_api: AI message saved with _id = {ai_result.inserted_id}")
        except Exception as db_error:
            print(f"❌ DEBUG chat_api: AI message save error = {db_error}")
        
        # Convert ObjectId to string for JSON response
        ai_msg_doc['_id'] = str(ai_result.inserted_id)
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'user_message': {
                'content': user_message,
                'timestamp': timestamp.isoformat(),
                'message_type': 'user'
            },
            'ai_response': {
                'content': ai_message,
                'timestamp': ai_msg_doc['timestamp'].isoformat(),
                'message_type': 'assistant',
                'intent': ai_response.get('intent', 'unknown'),
                'processing_time': processing_time
            }
        })
        
    except Exception as e:
        print(f"❌ DEBUG chat_api: General error = {e}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': f'Lỗi server: {str(e)}'
        }), 500

@model_bp.route('/model/commands')
@login_required 
def commands_interface():
    """Trang commands - coming soon"""
    return render_template('coming_soon.html', 
                         feature_name="AI Commands", 
                         description="Tự động tạo notes bằng lệnh AI")

@model_bp.route('/api/debug/chat-history')
@login_required
def debug_chat_history():
    """Debug chat history data"""
    user_id = session.get('user')
    
    if not user_id:
        return jsonify({'error': 'No user session'}), 401
    
    # Lấy tất cả messages của user
    all_messages = list(mongo.db.chat_messages.find({
        "user_id": user_id
    }).sort("timestamp", 1))
    
    # Convert ObjectId to string
    for msg in all_messages:
        msg['_id'] = str(msg['_id'])
        if isinstance(msg.get('user_id'), ObjectId):
            msg['user_id'] = str(msg['user_id'])
    
    return jsonify({
        'user_id': user_id,
        'message_count': len(all_messages),
        'messages': all_messages,
        'session_data': dict(session)
    })

@model_bp.route('/model/colab')
@login_required
def colab_interface():
    """Trang collaboration - coming soon"""
    return render_template('coming_soon.html',
                         feature_name="Collaborative Workspace",
                         description="Chia sẻ workspace với nhiều user")

