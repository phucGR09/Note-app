from functools import wraps
from flask import session, redirect, url_for, request

def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user"):
            # chuyển hướng về login, kèm tham số next để quay lại sau
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapper
