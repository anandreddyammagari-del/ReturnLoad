"""Small, dependency-light security layer for the local monolith.

Passwords use Argon2 through passlib when available. Session tokens are signed
HMAC tokens so the demo does not expose database IDs as bearer credentials.
"""

import base64, hashlib, hmac, json, os, time
from uuid import uuid4

try:
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
except ImportError:  # keeps the source tree testable before pip install
    pwd_context = None
SECRET = os.getenv("RETURNLOAD_SECRET", "development-only-change-this-secret")

if os.getenv("APP_ENV", "development").lower() != "development" and (
    len(SECRET) < 32 or SECRET.startswith("development-only")
):
    raise RuntimeError("Set a private RETURNLOAD_SECRET of at least 32 characters")


def hash_password(value: str) -> str:
    if pwd_context:
        return pwd_context.hash(value)
    salt = os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", value.encode(), salt.encode(), 310000).hex()
    return "pbkdf2$" + salt + "$" + digest


def verify_password(value: str, digest: str) -> bool:
    if digest.startswith("pbkdf2$"):
        _, salt, expected = digest.split("$", 2)
        return hmac.compare_digest(
            hashlib.pbkdf2_hmac("sha256", value.encode(), salt.encode(), 310000).hex(),
            expected,
        )
    try:
        return pwd_context.verify(value, digest) if pwd_context else False
    except Exception:
        return False


def issue_token(
    user_id: str, role: str, ttl_seconds: int = 3600, token_type: str = "access"
) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "typ": token_type,
        "jti": str(uuid4()),
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode())
        .decode()
        .rstrip("=")
    )
    sig = hmac.new(SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    return raw + "." + sig


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def decode_token(token: str) -> dict:
    raw, sig = token.split(".", 1)
    expected = hmac.new(SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise ValueError("invalid signature")
    payload = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    if payload["exp"] < int(time.time()):
        raise ValueError("expired token")
    return payload
