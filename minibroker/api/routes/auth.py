"""Authentication endpoints."""
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException, status

from minibroker.core.auth import create_access_token

router = APIRouter()


class TokenRequest(BaseModel):
    """Token request payload."""
    username: str
    password: str


class TokenResponse(BaseModel):
    """Token response payload."""
    access_token: str
    token_type: str = "bearer"


# Demo credentials - replace with proper user store in production
_DEMO_USERS = {
    "admin": "admin",
    "trader": "trader123",
}


@router.post("/token", response_model=TokenResponse, summary="Get JWT token")
def login(payload: TokenRequest):
    """Authenticate and return JWT token."""
    if _DEMO_USERS.get(payload.username) != payload.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    token = create_access_token({"sub": payload.username})
    return TokenResponse(access_token=token)
