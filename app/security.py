from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext
from passlib.hash import bcrypt as _bcrypt

from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

MIN_PASSWORD_BYTES = 8
MAX_PASSWORD_BYTES = 72  # bcrypt ignores everything after 72 bytes, so refuse longer passwords


def validate_password(plain: str) -> None:
    size = len(plain.encode("utf-8"))
    if size < MIN_PASSWORD_BYTES:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_BYTES} characters.")
    if size > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes.")


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


# Temporary passwords given out by the student import. Thousands are hashed in one request, and
# each student must replace theirs at first login, so a lower bcrypt cost is the right trade.
TEMPORARY_PASSWORD_ROUNDS = 10


def hash_temporary_password(plain: str) -> str:
    return _bcrypt.using(rounds=TEMPORARY_PASSWORD_ROUNDS).hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    if len(plain.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return False
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: int, token_version: int = 0, expires_minutes: int | None = None) -> str:
    minutes = settings.JWT_EXPIRE_MINUTES if expires_minutes is None else expires_minutes
    expire = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode(
        {"sub": str(user_id), "ver": token_version, "exp": expire}, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM
    )


def decode_access_token(token: str) -> tuple[int, int] | None:
    """(user id, token version) from a valid token, else None."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        return int(payload["sub"]), int(payload["ver"])
    except (JWTError, KeyError, ValueError, TypeError):
        return None
