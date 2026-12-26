import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import Institute, Role, User
from app.security import create_access_token, hash_password, validate_password
from app.titles import default_term_label, validate_title

router = APIRouter(prefix="/api", tags=["setup"])


class AdminIn(BaseModel):
    login_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    title: str | None = None
    password: str

    @field_validator("title")
    @classmethod
    def _title(cls, value: str | None) -> str | None:
        return validate_title(value)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        validate_password(value)
        return value


class SetupIn(BaseModel):
    institute_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    institute_type: Literal["school", "university", "institute"]
    term_label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)] | None = None
    attendance_threshold: int = Field(default=75, ge=0, le=100)
    admin: AdminIn


class SetupTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


async def require_setup_token(x_setup_token: str | None = Header(default=None)) -> None:
    supplied = (x_setup_token or "").encode()
    if not secrets.compare_digest(supplied, settings.SETUP_TOKEN.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Invalid setup token")


@router.get("/setup/status")
async def setup_status(session: AsyncSession = Depends(get_session)) -> dict[str, bool]:
    institute = (await session.execute(select(Institute.id))).first()
    return {"configured": institute is not None}


@router.post(
    "/setup",
    status_code=status.HTTP_201_CREATED,
    response_model=SetupTokenOut,
    dependencies=[Depends(require_setup_token)],
)
async def run_setup(body: SetupIn, session: AsyncSession = Depends(get_session)) -> SetupTokenOut:
    term_label = body.term_label or default_term_label(body.institute_type)
    if term_label is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="term_label is required for an institute (for example 'class', 'semester' or 'batch').",
        )
    already = HTTPException(status.HTTP_409_CONFLICT, detail="already_configured")
    if await session.get(Institute, 1) is not None:
        raise already

    admin = User(
        login_id=body.admin.login_id,
        name=body.admin.name,
        title=body.admin.title,
        role=Role.admin.value,
        password_hash=hash_password(body.admin.password),
        must_change_password=False,
    )
    session.add(
        Institute(
            id=1,
            name=body.institute_name,
            institute_type=body.institute_type,
            term_label=term_label,
            attendance_threshold=body.attendance_threshold,
        )
    )
    try:
        # The single-row key decides a race between two simultaneous setups: the loser fails here.
        await session.flush()
        session.add(admin)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise already
    return SetupTokenOut(access_token=create_access_token(admin.id, admin.token_version))
