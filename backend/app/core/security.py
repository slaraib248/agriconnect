"""JWT token generation/verification and secret/OTP hashing utilities."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from typing import Any, Dict, Optional

from jose import JWTError, jwt

from app.core.config import get_settings


def hash_secret(value: str) -> str:
    """Hash sensitive codes/tokens with salted SHA-256 HMAC using server secret."""
    settings = get_settings()
    return hmac.new(
        settings.JWT_SECRET.encode("utf-8"),
        value.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_secret(plain_value: str, hashed_value: str) -> bool:
    """Constant-time comparison for hashed secrets/OTPs."""
    expected = hash_secret(plain_value)
    return hmac.compare_digest(expected, hashed_value)


def create_access_token(
    subject: str,
    role: str,
    extra_claims: Optional[Dict[str, Any]] = None,
) -> str:
    """Create a signed JWT token embedding user ID and role."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate JWT; return None when invalid or expired."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError:
        return None
