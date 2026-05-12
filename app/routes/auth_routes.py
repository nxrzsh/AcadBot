from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from database import students_col
from auth import verify_password, create_token

router = APIRouter(prefix="/auth", tags=["Auth"])

class LoginRequest(BaseModel):
    usn: str
    password: str

@router.post("/login")
async def login(req: LoginRequest):
    student = await students_col.find_one({"usn": req.usn.upper()})
    if not student or not verify_password(req.password, student["password"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid USN or password")
    token = create_token(req.usn.upper())
    return {
        "access_token": token,
        "token_type": "bearer",
        "name": student["name"],
        "usn": student["usn"]
    }
