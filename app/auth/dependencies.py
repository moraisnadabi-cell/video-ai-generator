"""FastAPI dependencies for authentication."""
from __future__ import annotations
from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.auth.supabase_client import get_supabase

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    """
    Validates the Supabase JWT from Authorization header or session cookie.
    Returns the user dict from Supabase.
    Raises 401 if not authenticated.
    """
    token = None

    # 1. Try Authorization: Bearer <token>
    if credentials:
        token = credentials.credentials

    # 2. Fallback: session cookie
    if not token:
        token = request.cookies.get("sb_access_token")

    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        sb = get_supabase()
        response = sb.auth.get_user(token)
        if not response or not response.user:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        return {
            "id": response.user.id,
            "email": response.user.email,
            "name": (response.user.user_metadata or {}).get("full_name", ""),
            "avatar": (response.user.user_metadata or {}).get("avatar_url", ""),
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


async def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict | None:
    """Same as get_current_user but returns None instead of raising 401."""
    try:
        return await get_current_user(request, credentials)
    except HTTPException:
        return None
