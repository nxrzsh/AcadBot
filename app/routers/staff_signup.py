"""Staff ask for an account; the administrator approves or declines each request.

A request is not an account: it sits in its own table, nobody can sign in with it, and it becomes a
user only when the administrator approves it. The sign-up form is public, so it is off until the
administrator turns it on, each address may ask only a few times an hour, and the waiting list has a
ceiling. The app sends no email, so the administrator's own judgement ("do I know this name?") is
the check.
"""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, StringConstraints, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import require_roles
from app.models import Institute, Role, StaffSignup, User
from app.routers.users import UserOut
from app.security import hash_password, validate_password
from app.titles import validate_title

router = APIRouter(tags=["staff-signup"])

LoginId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

# One message for "an account has it" and "someone already asked for it", so the form does not say which.
LOGIN_ID_IN_USE = "That login ID is already in use. Choose another."


class SignupIn(BaseModel):
    login_id: LoginId
    name: Name
    title: str
    password: str

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return validate_title(value)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        validate_password(value)
        return value


class SignupReceived(BaseModel):
    status: str = "waiting_for_approval"


def _too_many(detail: str, wait: int | None = None) -> HTTPException:
    headers = {"Retry-After": str(wait)} if wait else None
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=detail, headers=headers)


@router.post("/api/staff-signup", status_code=status.HTTP_202_ACCEPTED, response_model=SignupReceived)
async def request_account(
    body: SignupIn, request: Request, session: AsyncSession = Depends(get_session)
) -> SignupReceived:
    institute = await session.get(Institute, 1)
    if institute is None or not institute.staff_signup_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Staff sign-up is closed.")

    throttle = request.app.state.signup_throttle
    ip = request.client.host if request.client else "unknown"
    wait = throttle.retry_after(ip)
    if wait:
        raise _too_many("Too many requests from this address. Try again later.", wait)
    throttle.record(ip)  # counted even if refused below, so probing for taken login IDs is not free

    ceiling = settings.STAFF_SIGNUP_MAX_PENDING
    if ceiling > 0:
        waiting = (await session.execute(select(func.count()).select_from(StaffSignup))).scalar_one()
        if waiting >= ceiling:
            raise _too_many("Too many requests are waiting for the administrator. Try again later.")

    key = body.login_id.lower()
    taken = (await session.execute(select(User.id).where(func.lower(User.login_id) == key))).first()
    if taken is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=LOGIN_ID_IN_USE)

    session.add(
        StaffSignup(
            login_id=body.login_id,
            name=body.name,
            title=body.title,
            password_hash=hash_password(body.password),
        )
    )
    try:
        await session.commit()
    except IntegrityError:  # someone asked for the same login ID at the same moment
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail=LOGIN_ID_IN_USE)
    return SignupReceived()


# ---- the administrator's side -----------------------------------------------------------------

admin_only = require_roles(Role.admin)


class SignupOut(BaseModel):
    """A waiting request. The password the person chose is never sent back."""

    id: int
    login_id: str
    name: str
    title: str
    created_at: datetime


@router.get("/api/admin/staff-signups", response_model=list[SignupOut])
async def list_requests(
    _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> list[SignupOut]:
    rows = (await session.execute(select(StaffSignup).order_by(StaffSignup.created_at, StaffSignup.id))).scalars()
    return [SignupOut.model_validate(row, from_attributes=True) for row in rows]


@router.post(
    "/api/admin/staff-signups/{signup_id}/approve", status_code=status.HTTP_201_CREATED, response_model=UserOut
)
async def approve(
    signup_id: int, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> UserOut:
    # The row is locked, so two administrators approving at once cannot both create the account.
    row = (
        await session.execute(select(StaffSignup).where(StaffSignup.id == signup_id).with_for_update())
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="That request is no longer waiting.")
    clash = (await session.execute(select(User.id).where(func.lower(User.login_id) == row.login_id.lower()))).first()
    if clash is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="An account with that login ID already exists. Decline this request.",
        )
    # Teaching staff only, and with the password they chose, so no change is forced at first sign-in.
    user = User(
        login_id=row.login_id,
        name=row.name,
        title=row.title,
        role=Role.staff.value,
        password_hash=row.password_hash,
        must_change_password=False,
    )
    session.add(user)
    await session.delete(row)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="An account with that login ID already exists.")
    return UserOut.model_validate(user, from_attributes=True)


@router.delete("/api/admin/staff-signups/{signup_id}", status_code=status.HTTP_204_NO_CONTENT)
async def decline(
    signup_id: int, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> Response:
    row = await session.get(StaffSignup, signup_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="That request is no longer waiting.")
    await session.delete(row)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
