from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.images import MAX_LOGO_BYTES, detect_image_type
from app.models import Institute, Role, User

router = APIRouter(prefix="/api", tags=["institute"])

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
TermLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Font = Literal["plain", "pixel"]
InfoText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]


class PublicInstitute(BaseModel):
    name: str
    institute_type: str
    term_label: str
    has_logo: bool
    staff_font: str
    student_font: str
    staff_signup_enabled: bool  # the sign-in page shows "request a staff account" only when this is true


class AdminInstitute(PublicInstitute):
    attendance_threshold: int
    staff_can_upload_institute_docs: bool
    info_text: str


class InstitutePatch(BaseModel):
    name: Name | None = None
    institute_type: Literal["school", "university", "institute"] | None = None
    term_label: TermLabel | None = None
    attendance_threshold: int | None = Field(default=None, ge=0, le=100)
    staff_can_upload_institute_docs: bool | None = None
    staff_signup_enabled: bool | None = None
    info_text: InfoText | None = None
    staff_font: Font | None = None
    student_font: Font | None = None

    @model_validator(mode="after")
    def _no_explicit_nulls(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


async def _institute(session: AsyncSession) -> Institute:
    institute = await session.get(Institute, 1)
    if institute is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_configured")
    return institute


def _admin_view(institute: Institute) -> AdminInstitute:
    return AdminInstitute(
        name=institute.name,
        institute_type=institute.institute_type,
        term_label=institute.term_label,
        has_logo=institute.logo_bytes is not None,
        staff_font=institute.staff_font,
        student_font=institute.student_font,
        staff_signup_enabled=institute.staff_signup_enabled,
        attendance_threshold=institute.attendance_threshold,
        staff_can_upload_institute_docs=institute.staff_can_upload_institute_docs,
        info_text=institute.info_text,
    )


@router.get("/institute", response_model=PublicInstitute)
async def public_profile(session: AsyncSession = Depends(get_session)) -> PublicInstitute:
    institute = await _institute(session)
    return PublicInstitute(
        name=institute.name,
        institute_type=institute.institute_type,
        term_label=institute.term_label,
        has_logo=institute.logo_bytes is not None,
        staff_font=institute.staff_font,
        student_font=institute.student_font,
        staff_signup_enabled=institute.staff_signup_enabled,
    )


@router.get("/institute/logo")
async def logo(session: AsyncSession = Depends(get_session)) -> Response:
    institute = await _institute(session)
    if institute.logo_bytes is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No logo")
    return Response(
        content=institute.logo_bytes,
        media_type=institute.logo_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"},
    )


@router.get("/admin/institute", response_model=AdminInstitute)
async def admin_profile(
    _: User = Depends(require_roles(Role.admin)), session: AsyncSession = Depends(get_session)
) -> AdminInstitute:
    return _admin_view(await _institute(session))


@router.patch("/admin/institute", response_model=AdminInstitute)
async def update_profile(
    body: InstitutePatch,
    _: User = Depends(require_roles(Role.admin)),
    session: AsyncSession = Depends(get_session),
) -> AdminInstitute:
    institute = await _institute(session)
    for field in body.model_fields_set:
        setattr(institute, field, getattr(body, field))
    await session.commit()
    return _admin_view(institute)


@router.put("/admin/institute/logo", status_code=status.HTTP_204_NO_CONTENT)
async def upload_logo(
    file: UploadFile,
    _: User = Depends(require_roles(Role.admin)),
    session: AsyncSession = Depends(get_session),
) -> Response:
    data = await file.read(MAX_LOGO_BYTES + 1)  # never read more than one byte over the limit
    if len(data) > MAX_LOGO_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="Logo must be 1 MB or smaller")
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The file is empty")
    image_type = detect_image_type(data)
    if image_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Logo must be a PNG, JPEG or WebP image"
        )
    institute = await _institute(session)
    institute.logo_bytes = data
    institute.logo_type = image_type
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
