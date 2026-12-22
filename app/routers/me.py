from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import Role, User
from app.attendance_view import AttendanceView, load_attendance_view
from app.section_view import SectionView, load_section_view

router = APIRouter(prefix="/api/me", tags=["me"])


@router.get("/section", response_model=SectionView)
async def my_section(
    user: User = Depends(require_roles(Role.student)), session: AsyncSession = Depends(get_session)
) -> SectionView:
    view = await load_section_view(session, user.id)
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="You have not been placed in a section yet")
    return view


@router.get("/attendance", response_model=AttendanceView)
async def my_attendance(
    user: User = Depends(require_roles(Role.student)), session: AsyncSession = Depends(get_session)
) -> AttendanceView:
    return await load_attendance_view(session, user.id)
