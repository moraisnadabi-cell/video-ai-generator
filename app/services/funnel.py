"""
Funil de conversão: cadastro → primeiro vídeo → upgrade.

Computado a partir de dados AUTORITATIVOS, não do onboarding frontend-driven
(que só registra um passo se o JS chamar /api/onboarding/complete-step):
  - Cadastros : UserProfile (criado no primeiro login)
  - Ativados  : usuários distintos com ≥1 vídeo na tabela `videos`
  - Pagantes  : Subscription ativa/trialing em plano != free

É a métrica que diz se a aquisição está virando uso e o uso virando receita —
o mínimo para abrir ao público sem lançar às cegas.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


def _rate(num: int, den: int) -> float:
    """Percentual num/den arredondado a 1 casa; 0.0 quando den == 0."""
    return round(100.0 * num / den, 1) if den else 0.0


async def compute_funnel(db: AsyncSession, days: int | None = None) -> dict:
    """
    Retorna estágios e taxas de conversão do funil.

    days: se informado (>0), filtra cada estágio por created_at >= agora-days.
          None (padrão) = funil acumulado (estado atual da base).
    """
    from app.models.billing import Subscription
    from app.models.user_profile import UserProfile
    from app.models.video import Video

    since = datetime.utcnow() - timedelta(days=days) if days else None

    # 1. Cadastros
    q_users = select(func.count(UserProfile.id))
    if since is not None:
        q_users = q_users.where(UserProfile.created_at >= since)
    signups = (await db.execute(q_users)).scalar() or 0

    # 2. Ativados — usuários DISTINTOS com pelo menos um vídeo
    q_act = select(func.count(func.distinct(Video.user_id))).where(Video.user_id != "")
    if since is not None:
        q_act = q_act.where(Video.created_at >= since)
    activated = (await db.execute(q_act)).scalar() or 0

    # 3. Pagantes — assinatura ativa em plano pago
    q_paid = select(func.count(Subscription.id)).where(
        Subscription.status.in_(("active", "trialing")),
        Subscription.plan_id != "free",
    )
    if since is not None:
        q_paid = q_paid.where(Subscription.created_at >= since)
    paid = (await db.execute(q_paid)).scalar() or 0

    return {
        "window_days": days,
        "stages": {
            "signups": signups,
            "activated": activated,
            "paid": paid,
        },
        "rates": {
            # % dos cadastros que geraram ≥1 vídeo
            "activation": _rate(activated, signups),
            # % dos cadastros que viraram pagantes
            "paid_conversion": _rate(paid, signups),
            # % dos ativados que viraram pagantes
            "activated_to_paid": _rate(paid, activated),
        },
    }
