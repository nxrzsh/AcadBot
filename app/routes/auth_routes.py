from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel
from database import students_col
from auth import verify_password, create_token
from config import settings
from ratelimit import LoginThrottle

router = APIRouter(prefix="/auth", tags=["Auth"])

throttle = LoginThrottle(
    window=settings.LOGIN_WINDOW_SECONDS,
    max_per_user=settings.LOGIN_MAX_FAILS_PER_USER,
    max_per_ip=settings.LOGIN_MAX_FAILS_PER_IP,
)

class LoginRequest(BaseModel):
    usn: str
    password: str

@router.post("/login")
async def login(req: LoginRequest, request: Request):
    usn = req.usn.upper()
    ip = request.client.host if request.client else "unknown"

    wait = throttle.retry_after(ip, usn)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )

    student = await students_col.find_one({"usn": usn})
    if not student or not verify_password(req.password, student["password"]):
        throttle.record_failure(ip, usn)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid USN or password")

    throttle.record_success(ip, usn)
    token = create_token(usn)
    return {
        "access_token": token,
        "token_type": "bearer",
        "name": student["name"],
        "usn": student["usn"]
    }
