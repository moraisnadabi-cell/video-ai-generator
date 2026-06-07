"""
Testes do gate de autenticação (app/auth/dependencies.py).

Garante que rotas protegidas NÃO são acessíveis sem credencial: sem token e sem
refresh cookie, get_current_user lança 401 antes de qualquer chamada ao Supabase
(nenhuma rede envolvida).
"""
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.auth.dependencies import get_current_user, get_optional_user


def _request(headers: dict | None = None) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "query_string": b"",
            "scheme": "http",
            "server": ("test", 80),
            "headers": raw,
        }
    )


async def test_get_current_user_raises_401_without_credentials():
    with pytest.raises(HTTPException) as ei:
        await get_current_user(_request(), None, None)
    assert ei.value.status_code == 401


async def test_get_optional_user_returns_none_without_credentials():
    assert await get_optional_user(_request(), None, None) is None
