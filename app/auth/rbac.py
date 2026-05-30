"""Role-Based Access Control — dependências FastAPI para controle de permissões."""
from fastapi import Depends, HTTPException
from app.auth.dependencies import get_current_user


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """Exige role 'admin'. Lança 403 para usuários comuns."""
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=403,
            detail="Acesso restrito a administradores.",
        )
    return user
