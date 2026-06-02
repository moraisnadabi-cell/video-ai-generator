"""Stripe integration — plan definitions and API helpers."""
from __future__ import annotations
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# ── Plan definitions ──────────────────────────────────────────────────────────
# video_limit: -1 = unlimited
PLANS: dict[str, dict] = {
    "free": {
        "name": "Free",
        "price_monthly": 0,
        "price_yearly": 0,
        "video_limit": 5,
        "auto_publish": False,
        "watermark": True,
        "advanced_analytics": False,
        "stripe_price_monthly": None,
        "stripe_price_yearly": None,
        "features": [
            "5 vídeos por mês",
            "Geração com IA",
            "Download MP4",
            "Marca d'água",
        ],
    },
    "starter": {
        "name": "Starter",
        "price_monthly": 1900,   # cents → $19
        "price_yearly": 15200,   # cents → $152 (20% off)
        "video_limit": 100,
        "auto_publish": True,
        "watermark": False,
        "advanced_analytics": False,
        "stripe_price_monthly": os.getenv("STRIPE_PRICE_STARTER_MONTHLY"),
        "stripe_price_yearly": os.getenv("STRIPE_PRICE_STARTER_YEARLY"),
        "features": [
            "100 vídeos por mês",
            "Publicação automática YouTube",
            "Sem marca d'água",
            "Analytics básicos",
            "Suporte por e-mail",
        ],
    },
    "pro": {
        "name": "Pro",
        "price_monthly": 4900,   # cents → $49
        "price_yearly": 39200,   # cents → $392 (20% off)
        "video_limit": -1,
        "auto_publish": True,
        "watermark": False,
        "advanced_analytics": True,
        "stripe_price_monthly": os.getenv("STRIPE_PRICE_PRO_MONTHLY"),
        "stripe_price_yearly": os.getenv("STRIPE_PRICE_PRO_YEARLY"),
        "features": [
            "Vídeos ilimitados",
            "Publicação automática (todos os canais)",
            "Analytics avançados + IA adaptativa",
            "Sem marca d'água",
            "Suporte prioritário",
        ],
    },
}


def _stripe():
    """Return configured stripe module or raise."""
    try:
        import stripe as _s
    except ImportError:
        raise RuntimeError("Pacote 'stripe' não instalado. Execute: pip install stripe")
    sk = os.getenv("STRIPE_SECRET_KEY", "")
    if not sk:
        raise ValueError("STRIPE_SECRET_KEY não configurado.")
    _s.api_key = sk
    return _s


def create_checkout_session(
    *,
    user_id: str,
    email: str,
    plan_id: str,
    interval: str,
    success_url: str,
    cancel_url: str,
    customer_id: Optional[str] = None,
) -> dict:
    """Create a Stripe Checkout session. Returns {checkout_url, session_id}."""
    stripe = _stripe()
    plan = PLANS.get(plan_id)
    if not plan or plan_id == "free":
        raise ValueError(f"Plano inválido para checkout: {plan_id}")

    price_id = (
        plan["stripe_price_monthly"] if interval == "monthly"
        else plan["stripe_price_yearly"]
    )
    if not price_id:
        raise ValueError(
            f"Stripe price ID não configurado para {plan_id}/{interval}. "
            "Defina STRIPE_PRICE_{PLAN}_{INTERVAL} no .env."
        )

    params: dict = {
        "mode": "subscription",
        "line_items": [{"price": price_id, "quantity": 1}],
        "success_url": success_url,
        "cancel_url": cancel_url,
        "metadata": {"user_id": user_id, "plan_id": plan_id, "interval": interval},
        "subscription_data": {
            "metadata": {"user_id": user_id, "plan_id": plan_id},
        },
        "allow_promotion_codes": True,
    }

    if customer_id:
        params["customer"] = customer_id
    else:
        params["customer_email"] = email

    session = stripe.checkout.Session.create(**params)
    return {"checkout_url": session.url, "session_id": session.id}


def create_portal_session(customer_id: str, return_url: str) -> str:
    """Create a Stripe Customer Portal session and return its URL."""
    stripe = _stripe()
    session = stripe.billing_portal.Session.create(
        customer=customer_id,
        return_url=return_url,
    )
    return session.url


def construct_webhook_event(payload: bytes, sig_header: str):
    """Validate Stripe webhook signature and return the event object."""
    stripe = _stripe()
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    if not secret:
        raise ValueError("STRIPE_WEBHOOK_SECRET não configurado.")
    return stripe.Webhook.construct_event(payload, sig_header, secret)


def plan_for_price_id(price_id: str) -> str:
    """Reverse-lookup plan_id from a Stripe price ID. Returns 'starter' as fallback."""
    for plan_id, plan in PLANS.items():
        if price_id and price_id in (
            plan.get("stripe_price_monthly"),
            plan.get("stripe_price_yearly"),
        ):
            return plan_id
    return "starter"
