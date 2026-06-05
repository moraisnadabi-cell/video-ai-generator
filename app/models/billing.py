"""Billing models: subscriptions, billing events, usage tracking, onboarding progress."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True, unique=True)
    plan_id: Mapped[str] = mapped_column(String(50), nullable=False, default="free")
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    # status: active | trialing | past_due | canceled | incomplete
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="active")
    interval: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly")
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class BillingEvent(Base):
    __tablename__ = "billing_events"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    stripe_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    # event_type: subscribed | updated | canceled | payment_succeeded | payment_failed | upgraded | downgraded
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    plan_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    amount: Mapped[int | None] = mapped_column(Integer, nullable=True)  # cents
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="brl")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class UsageTracking(Base):
    __tablename__ = "usage_tracking"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    videos_generated: Mapped[int] = mapped_column(Integer, default=0)
    videos_published: Mapped[int] = mapped_column(Integer, default=0)
    api_calls: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class DailyUsage(Base):
    """Contador DIÁRIO de créditos por usuário (anti-abuso de pico).

    Separado de UsageTracking (mensal) para não conflitar com a query mensal,
    que faz scalar_one_or_none sobre period_start >= início_do_mês.
    """
    __tablename__ = "daily_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    day: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)  # meia-noite UTC do dia
    videos_generated: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class OnboardingProgress(Base):
    __tablename__ = "onboarding_progress"

    user_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    # 0=start 1=youtube_connected 2=niche_selected 3=first_video 4=first_published 5=completed
    step_completed: Mapped[int] = mapped_column(Integer, default=0)
    youtube_connected: Mapped[bool] = mapped_column(Boolean, default=False)
    niche_selected: Mapped[str | None] = mapped_column(String(100), nullable=True)
    first_video_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    first_video_published: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
