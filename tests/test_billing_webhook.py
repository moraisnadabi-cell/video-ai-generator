"""
Testes do processamento de webhook do Stripe (app/routes/billing.py).

A validação de assinatura é responsabilidade do Stripe SDK (testada lá); aqui
exercitamos a LÓGICA que toca o banco: upsert de assinatura, idempotência por
stripe_event_id e cancelamento. Sem rede e sem chaves Stripe.
"""
from sqlalchemy import func, select

from app.routes.billing import _process_event
from app.models.billing import BillingEvent, Subscription
from app.services.usage_limiter import get_user_subscription


def _sub_created_obj(user_id: str = "u1", plan_id: str = "creator") -> dict:
    """Payload mínimo de customer.subscription.created (formato API nova)."""
    return {
        "id": "sub_123",
        "customer": "cus_1",
        "status": "active",
        "cancel_at_period_end": False,
        "metadata": {"user_id": user_id, "plan_id": plan_id},
        "items": {
            "data": [
                {
                    "current_period_start": 1_700_000_000,
                    "current_period_end": 1_702_592_000,
                    "price": {"id": "price_x", "recurring": {"interval": "month"}},
                }
            ]
        },
    }


async def _count(db, model, **filters) -> int:
    stmt = select(func.count()).select_from(model)
    for col, val in filters.items():
        stmt = stmt.where(getattr(model, col) == val)
    return (await db.execute(stmt)).scalar_one()


# ── Criação de assinatura ────────────────────────────────────────────────────────

async def test_subscription_created_upserts_subscription(db):
    await _process_event(
        "customer.subscription.created", _sub_created_obj(), "evt_1", db
    )

    sub = await get_user_subscription("u1", db)
    assert sub["plan_id"] == "creator"
    assert sub["status"] == "active"
    assert sub["stripe_customer_id"] == "cus_1"

    # Registrou exatamente um evento de billing
    assert await _count(db, BillingEvent, stripe_event_id="evt_1") == 1


# ── Idempotência ────────────────────────────────────────────────────────────────

async def test_webhook_is_idempotent_on_duplicate_event(db):
    obj = _sub_created_obj()
    await _process_event("customer.subscription.created", obj, "evt_dup", db)
    await _process_event("customer.subscription.created", obj, "evt_dup", db)

    # Reentrega do MESMO evento não duplica assinatura nem evento
    assert await _count(db, Subscription, user_id="u1") == 1
    assert await _count(db, BillingEvent, stripe_event_id="evt_dup") == 1


# ── Cancelamento ────────────────────────────────────────────────────────────────

async def test_subscription_deleted_marks_canceled(db):
    await _process_event(
        "customer.subscription.created", _sub_created_obj(), "evt_a", db
    )
    await _process_event(
        "customer.subscription.deleted", {"metadata": {"user_id": "u1"}}, "evt_b", db
    )

    # A linha existe com status canceled...
    row = (
        await db.execute(select(Subscription).where(Subscription.user_id == "u1"))
    ).scalar_one()
    assert row.status == "canceled"

    # ...e a leitura de cota volta a tratar o usuário como Free.
    sub = await get_user_subscription("u1", db)
    assert sub["plan_id"] == "free"
