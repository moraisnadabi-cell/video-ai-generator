"""Metadados de vídeo persistidos no banco (fonte da verdade da listagem).

Antes os vídeos eram listados varrendo o disco (meta_*.json), o que não sobrevive
a redeploys em hosts de disco efêmero (ex.: Railway). Agora os metadados ficam no
Postgres e os arquivos no R2 — ambos persistentes.
"""
from datetime import datetime

from sqlalchemy import String, Integer, Float, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Video(Base):
    __tablename__ = "videos"

    # filename = video_{id}_{ts}.mp4 (único e estável)
    filename: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(255), index=True, default="")
    topic: Mapped[str] = mapped_column(String(500), default="")
    style: Mapped[str | None] = mapped_column(String(100), nullable=True)
    voice: Mapped[str | None] = mapped_column(String(100), nullable=True)
    language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    caption_style: Mapped[str | None] = mapped_column(String(100), nullable=True)
    duration: Mapped[int] = mapped_column(Integer, default=0)
    viral_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    size_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    r2_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    thumb_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    script: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "filename": self.filename,
            "topic": self.topic,
            "style": self.style or "",
            "duration": self.duration or 0,
            "viral_score": self.viral_score,
            "size_mb": self.size_mb or 0,
            "thumbnail_url": self.thumb_url,
            "r2_url": self.r2_url or "",
            "download_url": self.r2_url or f"/video/download/{self.filename}",
            "created_at": int(self.created_at.timestamp()) if self.created_at else 0,
        }
