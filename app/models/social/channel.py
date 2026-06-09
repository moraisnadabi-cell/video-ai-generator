import uuid
import enum
from sqlalchemy import Column, String, DateTime, Boolean, Enum as SAEnum, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class Platform(str, enum.Enum):
    youtube = "youtube"
    tiktok = "tiktok"


class SocialChannel(Base):
    __tablename__ = "social_channels"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    platform = Column(SAEnum(Platform, name="platform_enum"), nullable=False, index=True)
    platform_channel_id = Column(String(255), nullable=False)

    name = Column(String(255), nullable=False)
    handle = Column(String(255))
    thumbnail_url = Column(Text)

    # Tokens stored as text; encrypt at rest in production
    access_token = Column(Text)
    refresh_token = Column(Text)
    token_expires_at = Column(DateTime(timezone=True))

    user_id = Column(String(255), nullable=True, index=True)

    is_active = Column(Boolean, default=True, nullable=False)
    # True quando o refresh token morreu (revogado/expirado) → precisa reconectar.
    needs_reauth = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    videos = relationship(
        "SocialVideo",
        back_populates="channel",
        cascade="all, delete-orphan",
        lazy="select",
    )
