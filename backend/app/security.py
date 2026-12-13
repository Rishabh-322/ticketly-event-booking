"""Password hashing and signed, expiring access tokens."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
import jwt


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600_000)
    return f'{salt}:{digest.hex()}'


def verify_password(password: str, stored: str) -> bool:
    salt, expected = stored.split(':', 1)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600_000)
    return hmac.compare_digest(digest.hex(), expected)


def issue_token(user_id: int, secret: str) -> str:
    return jwt.encode({'sub': str(user_id), 'exp': datetime.now(timezone.utc) + timedelta(hours=8)}, secret, algorithm='HS256')


def token_user(token: str, secret: str) -> int:
    return int(jwt.decode(token, secret, algorithms=['HS256'], options={'require': ['sub', 'exp']})['sub'])
