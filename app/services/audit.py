"""Utilitário de auditoria — registra ações críticas no banco de dados."""
from __future__ import annotations
import json
import logging
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


async def log_action(
    action: str,
    *,
    user_id: str | None = None,
    user_email: str | None = None,
    resource: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Persiste um registro de auditoria. Nunca lança exceção — fire-and-forget."""
    try:
        from app.database import get_db_ctx
        from app.models.audit_log import AuditLog

        async with get_db_ctx() as session:
            entry = AuditLog(
                user_id=user_id,
                user_email=user_email,
                action=action,
                resource=resource,
                ip_address=ip_address,
                details=json.dumps(details, ensure_ascii=False) if details else None,
                created_at=datetime.utcnow(),
            )
            session.add(entry)
            await session.commit()
    except Exception as exc:
        logger.warning("[audit] Falha ao gravar log de auditoria (%s): %s", action, exc)
