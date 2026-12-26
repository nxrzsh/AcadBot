from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, StringConstraints, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Role, User
from app.security import hash_password, validate_password
from app.titles import validate_title

router = APIRouter(prefix="/api/admin/users", tags=["users"])
admin_only = require_roles(Role.admin)

LoginId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
StaffRole = Literal["staff", "admin"]


class UserOut(BaseModel):
    id: int
    login_id: str
    name: str
    title: str | None
    role: str
    is_active: bool


class UserCreate(BaseModel):
    login_id: LoginId
    name: Name
    title: str
    role: StaffRole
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


class UserPatch(BaseModel):
    name: Name | None = None
    title: str | None = None
    role: StaffRole | None = None
    is_active: bool | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, value: str | None) -> str | None:
        return validate_title(value)

    @model_validator(mode="after")
    def _no_explicit_nulls(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ResetPassword(BaseModel):
    temporary_password: str

    @field_validator("temporary_password")
    @classmethod
    def _password(cls, value: str) -> str:
        validate_password(value)
        return value


def _out(user: User) -> UserOut:
    return UserOut.model_validate(user, from_attributes=True)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=UserOut)
async def create_user(
    body: UserCreate, _: User = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> UserOut:
    user = User(
        login_id=body.login_id,
        name=body.name,
        title=body.title,
        role=body.role,
        password_hash=hash_password(body.password),
        must_change_password=True,
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="That login ID is already in use")
    return _out(user)


@router.get("", response_model=list[UserOut])
async def list_users(
    role: Role | None = None,
    active: bool | None = None,
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> list[UserOut]:
    query = select(User).order_by(func.lower(User.login_id))
    if role is not None:
        query = query.where(User.role == role.value)
    if active is not None:
        query = query.where(User.is_active.is_(active))
    return [_out(u) for u in (await session.execute(query)).scalars()]


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    body: UserPatch,
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    changes = {f: getattr(body, f) for f in body.model_fields_set}
    if "role" in changes or "is_active" in changes:
        # Lock every admin row, always in id order, before touching the target. Two admins
        # removing each other then queue up instead of both seeing "another admin exists".
        admins = (
            await session.execute(
                select(User)
                .where(User.role == Role.admin.value)
                .order_by(User.id)
                .with_for_update()
                # The requester was loaded during authentication, before any lock wait. Without
                # this the guard would keep seeing that row's old "active" value.
                .execution_options(populate_existing=True)
            )
        ).scalars().all()
    else:
        admins = []
    user = await session.get(User, user_id, populate_existing=True)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such user")
    if user.role == Role.student.value and "role" in changes:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="A student's role cannot be changed here"
        )

    stays_active_admin = changes.get("role", user.role) == Role.admin.value and changes.get(
        "is_active", user.is_active
    )
    if user.role == Role.admin.value and user.is_active and not stays_active_admin:
        if not any(a.id != user.id and a.is_active for a in admins):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail="This is the last active admin. Make another admin first.",
            )

    for field, value in changes.items():
        setattr(user, field, value)
    await session.commit()
    return _out(user)


@router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    user_id: int,
    body: ResetPassword,
    _: User = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> Response:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such user")
    user.password_hash = hash_password(body.temporary_password)
    user.must_change_password = True
    user.token_version += 1  # any token already issued for this account stops working
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
