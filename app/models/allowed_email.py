"""Allowlist de e-mails — controle de acesso por convite.

Apenas e-mails presentes nesta tabela (ou em ADMIN_EMAIL / ALLOWED_EMAILS no
ambiente) podem criar conta / entrar. Gerenciável pelo painel admin.
"""
from datetime import datetime

from sqlalchemy import String, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AllowedEmail(Base):
    __tablename__ = "allowed_emails"

    email: Mapped[str] = mapped_column(String(255), primary_key=True)  # sempre lowercase
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(255), nullable=True)  # email do admin
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
