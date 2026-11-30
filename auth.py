"""
Authentication and Authorization module for BlindGrade AZ.
Implements PBKDF2 password hashing, secure token handling, and role-based access checks.
"""
import hashlib
import hmac
import json
import secrets
import time
from typing import Optional, Dict, Any
from fastapi import HTTPException, Header, Query, Cookie, Depends

from config import SECRET_KEY, TOKEN_EXPIRY_HOURS, ROLES

PBKDF2_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    """Hash password securely using PBKDF2-HMAC-SHA256 with random salt."""
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return f"{salt}${key.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored salt$hash string."""
    try:
        salt, expected_hex = stored_hash.split("$", 1)
        computed_key = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            PBKDF2_ITERATIONS,
        )
        return hmac.compare_digest(computed_key.hex(), expected_hex)
    except Exception:
        return False


def generate_session_token(user_id: int, role: str) -> str:
    """Generate a tamper-evident session token."""
    payload = {
        "user_id": user_id,
        "role": role,
        "ts": int(time.time()),
        "rnd": secrets.token_hex(8),
    }
    payload_str = json.dumps(payload, separators=(",", ":"))
    signature = hmac.new(
        SECRET_KEY.encode("utf-8"),
        payload_str.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    return f"{payload_str.encode('utf-8').hex()}.{signature}"


def parse_and_validate_token(token: str) -> Optional[Dict[str, Any]]:
    """Validate token signature and expiration."""
    if not token or "." not in token:
        return None
    try:
        hex_payload, signature = token.split(".", 1)
        payload_bytes = bytes.fromhex(hex_payload)
        expected_sig = hmac.new(
            SECRET_KEY.encode("utf-8"),
            payload_bytes,
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(signature, expected_sig):
            return None

        payload = json.loads(payload_bytes.decode("utf-8"))
        age = time.time() - payload.get("ts", 0)
        if age > (TOKEN_EXPIRY_HOURS * 3600):
            return None

        return payload
    except Exception:
        return None


def get_current_user_from_header(
    authorization: Optional[str] = Header(None),
    token: Optional[str] = Query(None),
    access_token: Optional[str] = Query(None),
    auth_token: Optional[str] = Query(None),
    blindgrade_token: Optional[str] = Cookie(None)
) -> Dict[str, Any]:
    """
    Dependency to retrieve and validate authenticated user.
    Accepts:
    1. Bearer token in Authorization header
    2. token, access_token, or auth_token in query parameters (?token=...)
    3. blindgrade_token in HTTP cookies
    """
    raw_token = None
    if isinstance(authorization, str) and authorization.strip():
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            raw_token = parts[1]
        elif len(parts) == 1:
            raw_token = parts[0]
    elif isinstance(token, str) and token.strip():
        raw_token = token.strip()
    elif isinstance(access_token, str) and access_token.strip():
        raw_token = access_token.strip()
    elif isinstance(auth_token, str) and auth_token.strip():
        raw_token = auth_token.strip()
    elif isinstance(blindgrade_token, str) and blindgrade_token.strip():
        raw_token = blindgrade_token.strip()

    if not raw_token:
        raise HTTPException(
            status_code=401,
            detail="Giriş tələb olunur (Authorization token tapılmadı)."
        )

    payload = parse_and_validate_token(raw_token)
    if not payload:
        raise HTTPException(
            status_code=401,
            detail="Sessiya müddəti bitib və ya token etibarsızdır. Zəhmət olmasa yenidən daxil olun."
        )

    from database import get_user_by_id
    user = get_user_by_id(payload["user_id"])
    if not user:
        raise HTTPException(
            status_code=401,
            detail="İstifadəçi tapılmadı."
        )

    return user


def require_role(*allowed_roles: str):
    """Dependency factory to enforce strict role-based access control."""
    def role_checker(current_user: Dict[str, Any] = Depends(get_current_user_from_header)) -> Dict[str, Any]:
        user_role = current_user.get("role")
        if user_role not in allowed_roles:
            role_names_az = {
                "tutor": "Tyutor",
                "teacher": "Müəllim",
                "student": "Tələbə"
            }
            allowed_az = ", ".join([role_names_az.get(r, r) for r in allowed_roles])
            raise HTTPException(
                status_code=403,
                detail=f"İcazə verilmədi. Bu əməliyyat üçün icazə verilən rollar: {allowed_az}."
            )
        return current_user
    return role_checker
