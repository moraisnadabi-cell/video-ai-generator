"""Stripe integration — plan definitions and API helpers."""
from __future__ import annotations
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# ── Plan definitions ──────────────────────────────────────────────────────────
# Limites por plano (anti-abuso — ver app/services/usage_limiter.py):
#   video_limit      : teto MENSAL de créditos. -1 = sem teto mensal (uso justo via diário).
#   daily_limit      : teto DIÁRIO de créditos. Suaviza a fila e impede "queimar o mês numa hora".
#   concurrent_limit : gerações simultâneas por usuário (impede 1 usuário tomar a fila inteira).
# 1 Short = 1 crédito; 1 longform = LONGFORM_WEIGHT créditos (render muito mais caro).
LONGFORM_WEIGHT = 3

# Plano único pago "Criadores" (R$ 97/mês) + teste grátis (Free, 5 vídeos/mês).
# Preços em centavos de REAL (BRL). 1 Short = 1 crédito; 1 longform = LONGFORM_WEIGHT créditos.
PLANS: dict[str, dict] = {
    "free": {
        "name": "Free",
        "price_monthly": 0,
        "price_yearly": 0,
        "video_limit": 5,
        "daily_limit": 2,
        "concurrent_limit": 1,
        "auto_publish": False,
        "watermark": True,
        "advanced_analytics": False,
        "stripe_price_monthly": None,
        "stripe_price_yearly": None,
        "features": [
            "5 vídeos por mês (até 2/dia)",
            "Geração com IA",
            "Download MP4",
            "Marca d'água",
        ],
    },
    "creator": {
        "name": "Criadores",
        "price_monthly": 9700,   # centavos → R$ 97,00
        "price_yearly": 0,       # sem cobrança anual — apenas mensal
        "video_limit": 100,
        "daily_limit": 15,
        "concurrent_limit": 2,
        "auto_publish": True,
        "watermark": False,
        "advanced_analytics": True,
        "stripe_price_monthly": os.getenv("STRIPE_PRICE_CREATOR_MONTHLY"),
        "stripe_price_yearly": None,
        "features": [
            "100 vídeos por mês (uso justo: 15/dia)",
            "Todas as funções da plataforma liberadas",
            "Publicação automática (YouTube/TikTok)",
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
    """Reverse-lookup plan_id from a Stripe price ID. Returns 'creator' as fallback."""
    for plan_id, plan in PLANS.items():
        if price_id and price_id in (
            plan.get("stripe_price_monthly"),
            plan.get("stripe_price_yearly"),
        ):
            return plan_id
    return "creator"
