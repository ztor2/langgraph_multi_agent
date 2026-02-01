from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from google.auth.transport import requests as grequests
from google.oauth2 import id_token
from jose import JWTError, jwt
from pydantic import BaseModel

from api.common.config.setting import get_config
from api.common.schema.auth_db import (
    LoginRequestModel,
    LoginResponseModel,
    LogoutResponseModel,
    SignupRequestModel,
    SignupResponseModel,
    UserReadModel,
)

ALGORITHM = "HS256"
SECRET_KEY = get_config().GOOGLE_SECRET_KEY
GOOGLE_CLIENT_ID = get_config().GOOGLE_CLIENT_ID

router = APIRouter()


class TokenRequest(BaseModel):
    token: str


def create_jwt(email: str) -> str:
    expiration = datetime.now(UTC) + timedelta(days=30)

    payload = {
        "exp": expiration,
        "sub": email,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


@router.post("/login", response_model=LoginResponseModel)
async def login(credentials: LoginRequestModel):
    """User login endpoint"""
    # TODO: Implement login logic
    return {"message": "Login endpoint - implement authentication logic"}


@router.post("/logout", response_model=LogoutResponseModel)
async def logout():
    """User logout endpoint"""
    # TODO: Implement logout logic
    return {"message": "Logout successful"}


@router.post("/signup", response_model=SignupResponseModel)
async def signup(user_data: SignupRequestModel):
    """User signup endpoint"""
    # TODO: Implement signup logic
    return {"message": "Signup endpoint - implement user creation logic"}


@router.get("/me")
async def _get_current_user(request: Request):
    """Get current user profile"""
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        return {"email": email}
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


@router.post("/google")
async def _post_google_auth(payload: TokenRequest):
    """Google auth endpoint"""
    try:
        idinfo = id_token.verify_oauth2_token(payload.token, grequests.Request(), GOOGLE_CLIENT_ID)
        if idinfo["iss"] not in ["accounts.google.com", "https://accounts.google.com"]:
            raise ValueError("Wrong issuer.")
        email = idinfo["email"]
        jwt_token = create_jwt(email)
        response = JSONResponse(content={"email": email})
        response.set_cookie(
            key="access_token", value=jwt_token, httponly=True, secure=False, samesite="lax", max_age=30 * 24 * 60 * 60
        )
        return response
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))
