"""Controle de acesso por convite (allowlist de e-mails).

Um e-mail pode entrar se for: admin (env ADMIN_EMAIL), estiver em ALLOWED_EMAILS
(env, separados por vírgula) ou na tabela allowed_emails (gerenciada no painel).
"""
import os


def _env_set(name: str) -> set[str]:
    return {e.strip().lower() for e in os.getenv(name, "").split(",") if e.strip()}


def admin_emails() -> set[str]:
    return _env_set("ADMIN_EMAIL")


def env_allowed_emails() -> set[str]:
    return _env_set("ALLOWED_EMAILS")


async def is_email_allowed(email: str) -> bool:
    """True se o e-mail está liberado para acessar a plataforma."""
    if not email:
        return False
    e = email.strip().lower()
    # Admins e a allowlist de ambiente não dependem do banco (sempre funcionam).
    if e in admin_emails() or e in env_allowed_emails():
        return True
    try:
        from sqlalchemy import select
        from app.database import get_db_ctx
        from app.models.allowed_email import AllowedEmail
        async with get_db_ctx() as db:
            r = await db.execute(select(AllowedEmail).where(AllowedEmail.email == e))
            return r.scalar_one_or_none() is not None
    except Exception:
        # Fail-closed para a parte de banco: em erro de DB, nega quem depende dele
        # (admins/env já foram liberados acima).
        return False
