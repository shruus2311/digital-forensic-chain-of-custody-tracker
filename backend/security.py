import base64
import hashlib
import hmac
import json
import os
import secrets
import time

KEY = os.getenv("APP_SECRET", "local-evidencechain-demo-secret-replace-before-deployment").encode()


def hash_password(password):
    salt = secrets.token_hex(16)
    result = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 240_000)
    return salt + ":" + result.hex()


def check_password(password, saved):
    try:
        salt, expected = saved.split(":")
        result = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 240_000)
        return hmac.compare_digest(result.hex(), expected)
    except (ValueError, AttributeError):
        return False


def token(user_id):
    payload = base64.urlsafe_b64encode(json.dumps({"uid": user_id, "exp": int(time.time())+12*3600}).encode()).decode()
    signature = hmac.new(KEY, payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def token_user(value):
    try:
        payload, signature = value.split(".")
        if not hmac.compare_digest(hmac.new(KEY, payload.encode(), hashlib.sha256).hexdigest(), signature):
            return None
        decoded = json.loads(base64.urlsafe_b64decode(payload))
        return int(decoded["uid"]) if int(decoded["exp"]) > time.time() else None
    except (ValueError, KeyError, TypeError):
        return None
