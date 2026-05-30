"""
Database engine and session factory for the Social Integration layer.
Defaults to SQLite for local dev; set DATABASE_URL for PostgreSQL in production.
"""
import os
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

_raw_url = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./social_integration.db")

# Support bare postgresql:// URLs from cloud providers
if _raw_url.startswith("postgresql://"):
    _raw_url = _raw_url.replace("postgresql://", "postgresql+asyncpg://", 1)
elif _raw_url.startswith("postgres://"):
    _raw_url = _raw_url.replace("postgres://", "postgresql+asyncpg://", 1)

DATABASE_URL = _raw_url

_connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    _connect_args = {"check_same_thread": False}

engine = create_async_engine(DATABASE_URL, echo=False, connect_args=_connect_args)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


@asynccontextmanager
async def get_db_ctx():
    """Async context manager for DB sessions outside of FastAPI dependency injection."""
    async with AsyncSessionLocal() as session:
        yield session


# Alias for routes that prefer context-manager style
get_session = get_db_ctx


async def init_db() -> None:
    """Create all tables on startup (idempotent)."""
    # Import models so SQLAlchemy registers them before create_all
    import app.models.user_profile       # noqa: F401
    import app.models.audit_log          # noqa: F401
    import app.models.social.channel    # noqa: F401
    import app.models.social.video      # noqa: F401
    import app.models.social.analytics  # noqa: F401
    import app.models.analytics.snapshot      # noqa: F401
    import app.models.analytics.retention     # noqa: F401
    import app.models.intelligence.viral_score     # noqa: F401
    import app.models.intelligence.pattern         # noqa: F401
    import app.models.intelligence.correlation     # noqa: F401
    import app.models.recommendation.recommendation  # noqa: F401
    import app.models.adaptive.channel_profile       # noqa: F401
    import app.models.adaptive.learning_signal       # noqa: F401
    import app.models.autonomous.strategic_memory    # noqa: F401
    import app.models.execution.experiment           # noqa: F401
    import app.models.execution.optimization         # noqa: F401
    import app.models.agents.memory                  # noqa: F401
    import app.models.realtime.events                # noqa: F401
    import app.models.predictive.forecasts           # noqa: F401
    import app.models.strategy.plans                 # noqa: F401
    import app.models.operations.records             # noqa: F401
    import app.models.cognitive.sessions             # noqa: F401
    import app.models.evolution.cycles               # noqa: F401
    import app.models.distributed.nodes              # noqa: F401
    import app.models.infrastructure.records         # noqa: F401
    import app.models.economy.economic_models        # noqa: F401
    import app.models.economy.negotiation_models     # noqa: F401
    import app.models.economy.resource_models        # noqa: F401
    import app.models.economy.strategic_value_models # noqa: F401
    import app.models.research.hypothesis_models     # noqa: F401
    import app.models.research.experimentation_models # noqa: F401
    import app.models.research.research_graph_models # noqa: F401
    import app.models.research.causal_models         # noqa: F401
    import app.models.research.recursive_memory_models # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Migrations: add columns that may not exist in older deployments
        from sqlalchemy import text
        if DATABASE_URL.startswith("postgresql"):
            await conn.execute(text(
                "ALTER TABLE social_channels ADD COLUMN IF NOT EXISTS user_id VARCHAR(255)"
            ))
        elif DATABASE_URL.startswith("sqlite"):
            result = await conn.execute(text("PRAGMA table_info(social_channels)"))
            existing_cols = {row[1] for row in result.fetchall()}
            if "user_id" not in existing_cols:
                await conn.execute(text(
                    "ALTER TABLE social_channels ADD COLUMN user_id VARCHAR(255)"
                ))
