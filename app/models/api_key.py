"""
Modelo de API Key — base para white-label B2B e automação do Channel Factory.

A chave em texto puro é mostrada UMA vez na criação; o banco guarda só o hash SHA-256.
O `prefix` (primeiros caracteres) é guardado em claro só para exibição/identificação.
"""
import hashlib
import secrets
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

_KEY_PREFIX = "vai_live_"   # video-ai live key


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, default="default")

    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    prefix: Mapped[str] = mapped_column(String(20), nullable=False)  # ex: vai_live_a1b2

    # White-label: marca exibida quando esta chave gera conteúdo (agência rebrand)
    brand_name: Mapped[str | None] = mapped_column(String(120), nullable=True)

    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rate_limit_per_hour: Mapped[int] = mapped_column(Integer, default=60, nullable=False)

    request_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # ── Helpers de geração/verificação ──────────────────────────────────────

    @staticmethod
    def generate_raw() -> str:
        """Gera uma nova chave em texto puro (mostrada só uma vez)."""
        return _KEY_PREFIX + secrets.token_hex(24)

    @staticmethod
    def hash_key(raw: str) -> str:
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def prefix_of(raw: str) -> str:
        return raw[:len(_KEY_PREFIX) + 4]   # vai_live_ + 4 chars
