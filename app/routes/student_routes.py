from fastapi import APIRouter, Depends, HTTPException
from database import students_col
from auth import get_current_user

router = APIRouter(prefix="/students", tags=["Students"])

@router.get("/me")
async def get_my_profile(usn: str = Depends(get_current_user)):
    student = await students_col.find_one({"usn": usn}, {"_id": 0, "password": 0})
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return student
