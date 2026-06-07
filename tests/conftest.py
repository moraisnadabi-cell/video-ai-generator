"""
Fixtures compartilhadas dos testes.

Cada teste recebe um banco SQLite EM MEMÓRIA isolado (StaticPool mantém uma única
conexão viva, então as tabelas criadas no setup persistem durante o teste). Nada
toca o banco real — os testes são determinísticos e não deixam resíduo.
"""
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base

# Importa os modelos para registrá-los na metadata ANTES do create_all.
import app.models.billing       # noqa: F401
import app.models.user_profile  # noqa: F401
import app.models.video         # noqa: F401


@pytest_asyncio.fixture
async def db() -> AsyncSession:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session

    await engine.dispose()
