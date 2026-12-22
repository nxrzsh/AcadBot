from typing import Literal

from fastapi import APIRouter

from app.titles import TITLES_BY_TYPE

router = APIRouter(prefix="/api", tags=["institute"])


@router.get("/titles")
async def list_titles(institute_type: Literal["school", "university", "institute"]) -> dict:
    return {"institute_type": institute_type, "titles": TITLES_BY_TYPE[institute_type]}
