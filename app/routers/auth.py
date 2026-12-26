from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import current_user, current_user_allow_pending
from app.models import User
from app.security import (
    create_access_token,
    hash_password,
    validate_password,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["auth"])

# Unknown users are checked against this so they cost the same time as a wrong password.
_DUMMY_HASH = hash_password("not-a-real-password")


# The same 100 characters a login ID may have when an account is made. The failed-login throttle keeps
# the login ID in memory, so without a limit one request could park megabytes there. Passwords over
# 72 bytes are refused anyway; the cap only keeps absurd ones out.
MAX_LOGIN_ID = 100
MAX_PASSWORD_CHARS = 256


class LoginIn(BaseModel):
    login_id: str = Field(max_length=MAX_LOGIN_ID)
    password: str = Field(max_length=MAX_PASSWORD_CHARS)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    must_change_password: bool


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=MAX_PASSWORD_CHARS)
    new_password: str = Field(max_length=MAX_PASSWORD_CHARS)


class MeOut(BaseModel):
    id: int
    login_id: str
    name: str
    title: str | None
    role: str
    must_change_password: bool


@router.post("/auth/login", response_model=TokenOut)
async def login(
    body: LoginIn, request: Request, session: AsyncSession = Depends(get_session)
) -> TokenOut:
    throttle = request.app.state.login_throttle
    ip = request.client.host if request.client else "unknown"
    login_id = body.login_id.strip()
    key = login_id.lower()

    wait = throttle.retry_after(ip, key)
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Try again later.",
            headers={"Retry-After": str(wait)},
        )

    user = (
        await session.execute(select(User).where(func.lower(User.login_id) == key))
    ).scalar_one_or_none()
    password_ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not user.is_active or not password_ok:
        throttle.record_failure(ip, key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Incorrect login ID or password")

    throttle.record_success(ip, key)
    return TokenOut(
        access_token=create_access_token(user.id, user.token_version), must_change_password=user.must_change_password
    )


@router.post("/auth/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: ChangePasswordIn,
    user: User = Depends(current_user_allow_pending),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    try:
        validate_password(body.new_password)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1  # signs this user out everywhere; they log in again with the new password
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeOut)
async def me(user: User = Depends(current_user)) -> MeOut:
    return MeOut.model_validate(user, from_attributes=True)
