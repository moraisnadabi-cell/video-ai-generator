"""
Channel Factory — modelo de série de produção automatizada.

Uma ChannelSeries define um "canal" (nicho + formato + cadência) que produz
vídeos em lote automaticamente. O agendador roda as séries devidas (next_run_at).
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON

from app.database import Base


class ChannelSeries(Base):
    __tablename__ = "channel_series"

    id         = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id    = Column(String(255), nullable=False, index=True)
    name       = Column(String(120), nullable=False, default="Minha Série")
    niche      = Column(String(300), nullable=False)

    # Formato de produção
    fmt            = Column(String(20), default="short")   # short | longform
    duration       = Column(Integer, default=30)           # segundos (short)
    minutes        = Column(Integer, default=6)            # minutos (longform)
    style          = Column(String(50), default="misterioso")
    language       = Column(String(10), default="pt-BR")
    voice          = Column(String(20), default="masculina")
    voice_mode     = Column(String(10), default="api")

    # Cadência
    videos_per_run = Column(Integer, default=3)
    cadence        = Column(String(20), default="once")    # once | daily | weekly
    enabled        = Column(Boolean, default=True)

    # Monetização por afiliado
    buyer_intent    = Column(Boolean, default=False)        # temas de intenção de compra
    affiliate_link  = Column(String(500), nullable=True)
    affiliate_pitch = Column(String(200), nullable=True)

    # Publicação YouTube
    youtube_channel_id = Column(String(36), nullable=True)
    auto_publish       = Column(Boolean, default=False)
    youtube_privacy    = Column(String(20), default="unlisted")

    # Estado
    status          = Column(String(20), default="idle")   # idle | running | done | error
    produced_topics = Column(JSON, default=list)           # histórico p/ anti-repetição
    total_produced  = Column(Integer, default=0)
    last_error      = Column(Text, nullable=True)

    next_run_at = Column(DateTime, nullable=True)
    last_run_at = Column(DateTime, nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)
