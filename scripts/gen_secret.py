import os
import secrets
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"

def set_kv(lines, key, value):
    key_eq = f"{key}="
    for i, ln in enumerate(lines):
        if ln.strip().startswith(key_eq):
            lines[i] = f"{key}={value}\n"
            return lines
    lines.append(f"{key}={value}\n")
    return lines

def main():
    secret = secrets.token_urlsafe(32)
    lines = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines(True)

    lines = set_kv(lines, "SECRET_KEY", secret)

    # giữ nguyên REDIS_URL/MONGO_URI nếu đã có; thêm mặc định nếu chưa
    if not any(l.startswith("REDIS_URL=") for l in lines):
        lines = set_kv(lines, "REDIS_URL", "redis://redis:6379/0")
    if not any(l.startswith("MONGO_URI=") for l in lines):
        lines = set_kv(lines, "MONGO_URI", "mongodb://mongo:27017/flasknote")

    ENV_PATH.write_text("".join(lines), encoding="utf-8")
    print(f"✅ SECRET_KEY mới đã được ghi vào {ENV_PATH}")

if __name__ == "__main__":
    main()
