from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Institute, Role, User
from app.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def current_user_allow_pending(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    """The signed-in user, loaded fresh from the database (role and active flag included)."""
    if credentials is None:
        raise _unauthorized()
    claims = decode_access_token(credentials.credentials)
    if claims is None:
        raise _unauthorized()
    user_id, token_version = claims
    user = await session.get(User, user_id)
    if user is None or not user.is_active or user.token_version != token_version:
        raise _unauthorized()
    return user


async def current_user(user: User = Depends(current_user_allow_pending)) -> User:
    if user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="must_change_password")
    return user


def require_roles(*roles: Role) -> Callable[..., User]:
    allowed = {str(r) for r in roles}

    async def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Not allowed for your role")
        return user

    return dependency


async def get_institute(session: AsyncSession = Depends(get_session)) -> Institute | None:
    return (await session.execute(select(Institute))).scalar_one_or_none()
