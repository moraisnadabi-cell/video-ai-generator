"""
Billing API routes — Stripe subscription management.

  GET  /api/billing/plans           — Public plan listing
  GET  /api/billing/status          — Current user subscription + usage
  POST /api/billing/create-checkout — Create Stripe Checkout session
  POST /api/billing/webhook         — Stripe webhook handler (no auth, sig-verified)
  GET  /api/billing/portal          — Redirect to Stripe Customer Portal
"""
from __future__ import annotations
import logging
import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.auth.dependencies import get_current_user
from app.database import get_db_ctx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/billing", tags=["billing"])


def _base_url() -> str:
    return os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")


# ── Public: list plans ────────────────────────────────────────────────────────

@router.get("/plans")
async def list_plans():
    """Returns all subscription plans (public endpoint)."""
    from app.services.stripe_service import PLANS
    return {
        plan_id: {
            "id": plan_id,
            "name": info["name"],
            "price_monthly": info["price_monthly"],
            "price_yearly": info["price_yearly"],
            "video_limit": info["video_limit"],
            "auto_publish": info["auto_publish"],
            "watermark": info["watermark"],
            "advanced_analytics": info["advanced_analytics"],
            "features": info["features"],
        }
        for plan_id, info in PLANS.items()
    }


# ── Authenticated: current subscription + usage ───────────────────────────────

@router.get("/status")
async def billing_status(current_user: dict = Depends(get_current_user)):
    """Returns the current user's plan, status, and monthly usage."""
    from app.services.stripe_service import PLANS
    from app.services.usage_limiter import get_user_subscription, get_current_period_usage

    user_id = current_user["id"]
    async with get_db_ctx() as db:
        sub = await get_user_subscription(user_id, db)
        used = await get_current_period_usage(user_id, db)

    # .get com fallback: assinantes em planos legados (starter/pro) não quebram o endpoint
    plan = PLANS.get(sub["plan_id"], PLANS["free"])
    limit: int = plan["video_limit"]

    return {
        "plan_id": sub["plan_id"],
        "plan_name": plan["name"],
        "status": sub["status"],
        "cancel_at_period_end": sub["cancel_at_period_end"],
        "current_period_end": (
            sub["current_period_end"].isoformat()
            if sub["current_period_end"]
            else None
        ),
        "usage": {
            "videos_generated": used,
            "videos_limit": limit,
            "videos_remaining": max(0, limit - used) if limit != -1 else -1,
        },
        "features": {
            "auto_publish": plan["auto_publish"],
            "watermark": plan["watermark"],
            "advanced_analytics": plan["advanced_analytics"],
        },
        "has_stripe": bool(sub.get("stripe_customer_id")),
    }


# ── Create Stripe Checkout ────────────────────────────────────────────────────

@router.post("/create-checkout")
async def create_checkout(
    data: dict = Body(...),
    current_user: dict = Depends(get_current_user),
):
    """
    Create a Stripe Checkout session for upgrading to the Criadores plan.
    Body: { "plan_id": "creator", "interval": "monthly" }
    Returns: { "checkout_url": "...", "session_id": "..." }
    """
    from app.services.stripe_service import PLANS, create_checkout_session
    from app.services.usage_limiter import get_user_subscription

    plan_id = str(data.get("plan_id", "")).strip()
    interval = str(data.get("interval", "monthly")).strip()

    if plan_id not in PLANS or plan_id == "free":
        raise HTTPException(status_code=400, detail="Plano inválido.")
    if interval not in ("monthly", "yearly"):
        raise HTTPException(status_code=400, detail="Intervalo inválido (monthly|yearly).")

    user_id = current_user["id"]
    email = current_user["email"]
    base = _base_url()

    customer_id = None
    async with get_db_ctx() as db:
        sub = await get_user_subscription(user_id, db)
        customer_id = sub.get("stripe_customer_id")

    try:
        result = create_checkout_session(
            user_id=user_id,
            email=email,
            plan_id=plan_id,
            interval=interval,
            success_url=f"{base}/billing/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{base}/billing",
            customer_id=customer_id,
        )
        return result
    except Exception as exc:
        logger.error("[billing] create_checkout failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Erro ao criar sessão de pagamento: {exc}",
        )


# ── Stripe Customer Portal ────────────────────────────────────────────────────

@router.get("/portal")
async def billing_portal(current_user: dict = Depends(get_current_user)):
    """Redirect authenticated user to Stripe Customer Portal."""
    from app.services.stripe_service import create_portal_session
    from app.services.usage_limiter import get_user_subscription

    user_id = current_user["id"]
    async with get_db_ctx() as db:
        sub = await get_user_subscription(user_id, db)

    customer_id = sub.get("stripe_customer_id")
    if not customer_id:
        raise HTTPException(
            status_code=400,
            detail="Nenhuma assinatura Stripe encontrada. Faça um upgrade primeiro.",
        )

    try:
        portal_url = create_portal_session(customer_id, f"{_base_url()}/billing")
        return RedirectResponse(url=portal_url, status_code=302)
    except Exception as exc:
        logger.error("[billing] portal session failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Erro ao abrir portal: {exc}")


# ── Stripe Webhook ────────────────────────────────────────────────────────────

@router.post("/webhook")
async def stripe_webhook(request: Request):
    """
    Receives and processes Stripe webhook events.
    Validates signature with STRIPE_WEBHOOK_SECRET.
    No authentication header — Stripe posts directly.
    """
    import json

    from app.services.stripe_service import construct_webhook_event

    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")

    try:
        construct_webhook_event(payload, sig)  # valida a assinatura (lança se inválida)
    except Exception as exc:
        logger.warning("[billing] invalid webhook: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    # Processa o JSON CRU como dict puro. O objeto retornado por
    # construct_webhook_event é um StripeObject que NÃO suporta .get() de forma
    # confiável (AttributeError) — usar o payload garante dicts nativos.
    event_dict: dict = json.loads(payload)
    event_type: str = event_dict["type"]
    obj: dict = event_dict["data"]["object"]
    stripe_event_id: str = event_dict["id"]

    logger.info("[billing] webhook: %s (%s)", event_type, stripe_event_id)

    proc_error: str | None = None
    async with get_db_ctx() as db:
        try:
            await _process_event(event_type, obj, stripe_event_id, db)
        except Exception as exc:
            logger.exception("[billing] webhook processing error (%s)", event_type)
            proc_error = f"{type(exc).__name__}: {exc}"

    # Sempre 200 (não faz o Stripe reenviar em loop), mas expõe o erro no corpo
    # para diagnóstico quando não há acesso aos logs.
    if proc_error:
        return {"received": True, "processing_error": proc_error}
    return {"received": True}


async def _process_event(
    event_type: str, obj: dict, stripe_event_id: str, db
) -> None:
    """Apply a single Stripe event to the database (idempotent)."""
    from app.models.billing import BillingEvent, Subscription

    # Idempotency guard
    existing = (
        await db.execute(
            select_billing_event(stripe_event_id)
        )
    ).scalar_one_or_none()
    if existing:
        return

    if event_type in ("customer.subscription.created", "customer.subscription.updated"):
        await _upsert_subscription(obj, stripe_event_id, db)

    elif event_type == "customer.subscription.deleted":
        user_id = (obj.get("metadata") or {}).get("user_id")
        if user_id:
            from sqlalchemy import select
            res = await db.execute(
                select(Subscription).where(Subscription.user_id == user_id)
            )
            sub = res.scalar_one_or_none()
            if sub:
                sub.status = "canceled"
                sub.updated_at = datetime.utcnow()
            db.add(
                BillingEvent(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    stripe_event_id=stripe_event_id,
                    event_type="canceled",
                    plan_id=sub.plan_id if sub else None,
                    currency="brl",
                )
            )

    elif event_type == "invoice.payment_succeeded":
        user_id = await _user_from_customer(obj.get("customer", ""), db)
        if user_id:
            db.add(
                BillingEvent(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    stripe_event_id=stripe_event_id,
                    event_type="payment_succeeded",
                    amount=obj.get("amount_paid"),
                    currency=obj.get("currency", "brl"),
                )
            )

    elif event_type == "invoice.payment_failed":
        user_id = await _user_from_customer(obj.get("customer", ""), db)
        if user_id:
            from sqlalchemy import select
            db.add(
                BillingEvent(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    stripe_event_id=stripe_event_id,
                    event_type="payment_failed",
                    currency=obj.get("currency", "brl"),
                )
            )
            res = await db.execute(
                select(Subscription).where(Subscription.user_id == user_id)
            )
            sub = res.scalar_one_or_none()
            if sub:
                sub.status = "past_due"
                sub.updated_at = datetime.utcnow()

    await db.commit()


def select_billing_event(stripe_event_id: str):
    from sqlalchemy import select
    from app.models.billing import BillingEvent
    return select(BillingEvent).where(BillingEvent.stripe_event_id == stripe_event_id)


async def _upsert_subscription(obj: dict, stripe_event_id: str, db) -> None:
    from sqlalchemy import select
    from app.models.billing import BillingEvent, Subscription
    from app.services.stripe_service import PLANS, plan_for_price_id

    meta = obj.get("metadata") or {}
    user_id = meta.get("user_id")
    if not user_id:
        return

    customer_id = obj.get("customer")
    stripe_sub_id = obj.get("id")
    status = obj.get("status", "active")
    cancel_at_period_end = obj.get("cancel_at_period_end", False)

    items = (obj.get("items") or {}).get("data") or []

    # Datas de período: na API nova (dahlia) saíram do nível da assinatura e
    # vivem em items[].current_period_*. Faz fallback para os dois formatos.
    first_item = items[0] if items else {}
    ps = obj.get("current_period_start") or first_item.get("current_period_start")
    pe = obj.get("current_period_end") or first_item.get("current_period_end")
    period_start = datetime.utcfromtimestamp(ps) if ps else None
    period_end = datetime.utcfromtimestamp(pe) if pe else None

    # Determine plan from metadata or price lookup
    plan_id = meta.get("plan_id") or "creator"
    if items:
        price_id = (items[0].get("price") or {}).get("id", "")
        plan_id = plan_for_price_id(price_id) or plan_id

    interval_raw = ""
    if items:
        interval_raw = ((items[0].get("price") or {}).get("recurring") or {}).get("interval", "")
    interval = "yearly" if interval_raw == "year" else "monthly"

    res = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    sub = res.scalar_one_or_none()

    if sub:
        old_plan = sub.plan_id
        sub.plan_id = plan_id
        sub.stripe_customer_id = customer_id
        sub.stripe_subscription_id = stripe_sub_id
        sub.status = status
        sub.interval = interval
        sub.current_period_start = period_start
        sub.current_period_end = period_end
        sub.cancel_at_period_end = cancel_at_period_end
        sub.updated_at = datetime.utcnow()
        evt_type = "upgraded" if old_plan != plan_id else "updated"
    else:
        sub = Subscription(
            id=str(uuid.uuid4()),
            user_id=user_id,
            plan_id=plan_id,
            stripe_customer_id=customer_id,
            stripe_subscription_id=stripe_sub_id,
            status=status,
            interval=interval,
            current_period_start=period_start,
            current_period_end=period_end,
            cancel_at_period_end=cancel_at_period_end,
        )
        db.add(sub)
        evt_type = "subscribed"

    db.add(
        BillingEvent(
            id=str(uuid.uuid4()),
            user_id=user_id,
            stripe_event_id=stripe_event_id,
            event_type=evt_type,
            plan_id=plan_id,
            currency="brl",
        )
    )


async def _user_from_customer(customer_id: str, db) -> str | None:
    if not customer_id:
        return None
    from sqlalchemy import select
    from app.models.billing import Subscription
    res = await db.execute(
        select(Subscription.user_id).where(Subscription.stripe_customer_id == customer_id)
    )
    row = res.first()
    return row[0] if row else None
