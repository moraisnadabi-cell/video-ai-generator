"""API do painel administrativo. Todas as rotas exigem role 'admin'."""
from __future__ import annotations
import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func, delete

from app.auth.rbac import require_admin
from app.database import get_db_ctx

router = APIRouter(prefix="/api/admin", tags=["admin"])

_OUTPUT_DIR = Path(__file__).parent.parent / "static" / "outputs"


# ── Estatísticas gerais ───────────────────────────────────────────────────────

@router.get("/stats")
async def get_stats(admin: dict = Depends(require_admin)):
    """Métricas gerais da plataforma."""
    from app.models.user_profile import UserProfile

    total_bytes = sum(
        f.stat().st_size for f in _OUTPUT_DIR.iterdir() if f.is_file()
    ) if _OUTPUT_DIR.exists() else 0
    free_bytes = shutil.disk_usage(_OUTPUT_DIR).free

    now = datetime.utcnow()
    daily: dict[str, int] = {}
    for i in range(7):
        day = (now - timedelta(days=i)).strftime("%Y-%m-%d")
        daily[day] = 0

    total_videos = 0
    for f in _OUTPUT_DIR.glob("meta_*.json"):
        try:
            mtime = datetime.utcfromtimestamp(f.stat().st_mtime)
            day = mtime.strftime("%Y-%m-%d")
            if day in daily:
                daily[day] += 1
            total_videos += 1
        except Exception:
            pass

    async with get_db_ctx() as session:
        total_users = (
            await session.execute(select(func.count(UserProfile.id)))
        ).scalar() or 0
        active_cutoff = now - timedelta(days=7)
        active_users = (
            await session.execute(
                select(func.count(UserProfile.id)).where(
                    UserProfile.last_seen >= active_cutoff
                )
            )
        ).scalar() or 0

    return {
        "total_users": total_users,
        "total_videos": total_videos,
        "active_users_7d": active_users,
        "storage_used_mb": round(total_bytes / (1024 * 1024), 1),
        "storage_free_mb": round(free_bytes / (1024 * 1024), 1),
        "videos_by_day": dict(sorted(daily.items())),
    }


# ── Funil de conversão ────────────────────────────────────────────────────────

@router.get("/funnel")
async def get_funnel(days: int = 0, admin: dict = Depends(require_admin)):
    """Funil cadastro → primeiro vídeo → upgrade. days>0 limita a janela."""
    from app.services.funnel import compute_funnel

    window = days if days and days > 0 else None
    async with get_db_ctx() as session:
        return await compute_funnel(session, days=window)


# ── Gestão de usuários ────────────────────────────────────────────────────────

@router.get("/users")
async def list_users(
    page: int = 1,
    limit: int = 20,
    search: str = "",
    admin: dict = Depends(require_admin),
):
    """Lista todos os usuários com paginação e busca."""
    from app.models.user_profile import UserProfile

    offset = (page - 1) * limit

    async with get_db_ctx() as session:
        base_q = select(UserProfile)
        count_q = select(func.count(UserProfile.id))

        if search:
            like = f"%{search}%"
            base_q = base_q.where(
                UserProfile.email.ilike(like) | UserProfile.name.ilike(like)
            )
            count_q = count_q.where(
                UserProfile.email.ilike(like) | UserProfile.name.ilike(like)
            )

        total = (await session.execute(count_q)).scalar() or 0
        result = await session.execute(
            base_q.order_by(UserProfile.created_at.desc()).offset(offset).limit(limit)
        )
        users = result.scalars().all()

    # Contar vídeos por usuário (de metafiles em disco)
    video_counts: dict[str, int] = {}
    for f in _OUTPUT_DIR.glob("meta_*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            uid = data.get("user_id", "")
            video_counts[uid] = video_counts.get(uid, 0) + 1
        except Exception:
            pass

    # Resolver o plano de cada usuário (assinatura ativa/trialing → pago).
    # Tolerante a falhas: se o billing pifar, todos caem em Free e a lista NÃO quebra.
    from app.models.billing import Subscription
    from app.services.stripe_service import PLANS

    user_ids = [u.id for u in users]
    subs_map: dict[str, Subscription] = {}
    if user_ids:
        try:
            async with get_db_ctx() as session:
                sub_rows = (await session.execute(
                    select(Subscription).where(Subscription.user_id.in_(user_ids))
                )).scalars().all()
                subs_map = {s.user_id: s for s in sub_rows}
        except Exception:
            subs_map = {}

    def _resolve_plan(uid: str) -> dict:
        sub = subs_map.get(uid)
        if sub and sub.status in ("active", "trialing") and sub.plan_id != "free":
            plan = PLANS.get(sub.plan_id, PLANS["free"])
            return {"plan_id": sub.plan_id, "plan_name": plan["name"], "sub_status": sub.status}
        return {"plan_id": "free", "plan_name": PLANS["free"]["name"], "sub_status": (sub.status if sub else None)}

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "name": u.name or "",
                "avatar_url": u.avatar_url or "",
                "role": u.role,
                "status": u.status,
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "last_seen": u.last_seen.isoformat() if u.last_seen else None,
                "videos_count": video_counts.get(u.id, 0),
                **_resolve_plan(u.id),
            }
            for u in users
        ],
    }


@router.post("/users/{user_id}/suspend")
async def suspend_user(user_id: str, admin: dict = Depends(require_admin)):
    """Suspende um usuário (impede login futuro)."""
    from app.models.user_profile import UserProfile
    from app.services.audit import log_action

    async with get_db_ctx() as session:
        result = await session.execute(
            select(UserProfile).where(UserProfile.id == user_id)
        )
        profile = result.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=404, detail="Usuário não encontrado")
        if profile.role == "admin":
            raise HTTPException(status_code=403, detail="Não é possível suspender um administrador")
        profile.status = "suspended"
        await session.commit()
        target_email = profile.email

    await log_action(
        "user_suspended",
        user_id=admin["id"],
        user_email=admin["email"],
        resource=user_id,
        details={"target_email": target_email},
    )
    return {"status": "suspended"}


@router.post("/users/{user_id}/activate")
async def activate_user(user_id: str, admin: dict = Depends(require_admin)):
    """Reativa uma conta suspensa."""
    from app.models.user_profile import UserProfile
    from app.services.audit import log_action

    async with get_db_ctx() as session:
        result = await session.execute(
            select(UserProfile).where(UserProfile.id == user_id)
        )
        profile = result.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=404, detail="Usuário não encontrado")
        profile.status = "active"
        await session.commit()
        target_email = profile.email

    await log_action(
        "user_activated",
        user_id=admin["id"],
        user_email=admin["email"],
        resource=user_id,
        details={"target_email": target_email},
    )
    return {"status": "active"}


@router.post("/users/{user_id}/role")
async def change_user_role(
    user_id: str, body: dict, admin: dict = Depends(require_admin)
):
    """Altera o role de um usuário (admin/user)."""
    from app.models.user_profile import UserProfile
    from app.services.audit import log_action

    new_role = body.get("role", "")
    if new_role not in ("admin", "user"):
        raise HTTPException(status_code=400, detail="Role inválido. Use 'admin' ou 'user'")

    async with get_db_ctx() as session:
        result = await session.execute(
            select(UserProfile).where(UserProfile.id == user_id)
        )
        profile = result.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=404, detail="Usuário não encontrado")
        old_role = profile.role
        profile.role = new_role
        await session.commit()
        target_email = profile.email

    await log_action(
        "user_role_changed",
        user_id=admin["id"],
        user_email=admin["email"],
        resource=user_id,
        details={"target_email": target_email, "from": old_role, "to": new_role},
    )
    return {"role": new_role}


@router.post("/users/{user_id}/downgrade")
async def downgrade_user(user_id: str, admin: dict = Depends(require_admin)):
    """
    Rebaixa o usuário para Free cancelando a assinatura no banco.

    Útil para limpar contas de teste que ficaram com assinatura paga (ex.: checkout
    em modo teste do Stripe). Marca a Subscription como 'canceled' — como a resolução
    de plano só considera 'active'/'trialing', a conta volta a Free na hora (e passa
    a receber marca d'água). NÃO mexe no Stripe; é só o estado local.
    """
    from app.models.billing import BillingEvent, Subscription
    from app.services.audit import log_action

    async with get_db_ctx() as session:
        sub = (await session.execute(
            select(Subscription).where(Subscription.user_id == user_id)
        )).scalar_one_or_none()

        if not sub or sub.status not in ("active", "trialing") or sub.plan_id == "free":
            raise HTTPException(status_code=400, detail="Usuário já está no plano Free.")

        old_plan = sub.plan_id
        sub.status = "canceled"
        sub.cancel_at_period_end = True
        sub.updated_at = datetime.utcnow()

        session.add(BillingEvent(
            user_id=user_id,
            event_type="downgraded",
            plan_id="free",
            currency="brl",
        ))
        await session.commit()

    await log_action(
        "user_downgraded",
        user_id=admin["id"],
        user_email=admin["email"],
        resource=user_id,
        details={"from": old_plan, "to": "free"},
    )
    return {"plan_id": "free", "status": "canceled"}


@router.delete("/users/{user_id}")
async def delete_user(user_id: str, admin: dict = Depends(require_admin)):
    """Remove permanentemente um usuário do sistema."""
    from app.models.user_profile import UserProfile
    from app.services.audit import log_action

    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="Você não pode excluir sua própria conta")

    async with get_db_ctx() as session:
        result = await session.execute(
            select(UserProfile).where(UserProfile.id == user_id)
        )
        profile = result.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=404, detail="Usuário não encontrado")
        target_email = profile.email
        await session.execute(delete(UserProfile).where(UserProfile.id == user_id))
        await session.commit()

    await log_action(
        "user_deleted",
        user_id=admin["id"],
        user_email=admin["email"],
        resource=user_id,
        details={"target_email": target_email},
    )
    return {"status": "deleted"}


# ── Logs de auditoria ─────────────────────────────────────────────────────────

@router.get("/audit-logs")
async def get_audit_logs(
    page: int = 1,
    limit: int = 50,
    action: str = "",
    admin: dict = Depends(require_admin),
):
    """Lista registros de auditoria com paginação e filtro por ação."""
    from app.models.audit_log import AuditLog

    offset = (page - 1) * limit

    async with get_db_ctx() as session:
        base_q = select(AuditLog).order_by(AuditLog.created_at.desc())
        count_q = select(func.count(AuditLog.id))

        if action:
            base_q = base_q.where(AuditLog.action == action)
            count_q = count_q.where(AuditLog.action == action)

        total = (await session.execute(count_q)).scalar() or 0
        result = await session.execute(base_q.offset(offset).limit(limit))
        logs = result.scalars().all()

    return {
        "total": total,
        "page": page,
        "logs": [
            {
                "id": lg.id,
                "user_id": lg.user_id,
                "user_email": lg.user_email,
                "action": lg.action,
                "resource": lg.resource,
                "ip_address": lg.ip_address,
                "details": lg.details,
                "created_at": lg.created_at.isoformat() if lg.created_at else None,
            }
            for lg in logs
        ],
    }


# ── Allowlist de acesso (convites) ────────────────────────────────────────────

@router.get("/allowed-emails")
async def list_allowed_emails(admin: dict = Depends(require_admin)):
    """Lista e-mails liberados: admins (env), ALLOWED_EMAILS (env) e tabela."""
    from app.models.allowed_email import AllowedEmail
    from app.auth.access_control import admin_emails, env_allowed_emails

    async with get_db_ctx() as session:
        result = await session.execute(select(AllowedEmail).order_by(AllowedEmail.created_at.desc()))
        rows = result.scalars().all()

    return {
        "admins_env": sorted(admin_emails()),
        "allowed_env": sorted(env_allowed_emails()),
        "allowed_db": [
            {"email": r.email, "note": r.note, "created_by": r.created_by,
             "created_at": r.created_at.isoformat() if r.created_at else None}
            for r in rows
        ],
    }


@router.post("/allowed-emails")
async def add_allowed_email(body: dict, admin: dict = Depends(require_admin)):
    """Adiciona um e-mail à allowlist (libera o cadastro/login dessa conta)."""
    from app.models.allowed_email import AllowedEmail
    from app.services.audit import log_action

    email = str(body.get("email", "")).strip().lower()
    note = (str(body.get("note", "")).strip() or None)
    if "@" not in email or " " in email:
        raise HTTPException(status_code=400, detail="E-mail inválido.")

    async with get_db_ctx() as session:
        existing = await session.execute(select(AllowedEmail).where(AllowedEmail.email == email))
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="E-mail já está na allowlist.")
        session.add(AllowedEmail(email=email, note=note, created_by=admin["email"]))
        await session.commit()

    await log_action("allowed_email_added", user_id=admin["id"],
                     user_email=admin["email"], resource=email, details={"note": note})
    return {"status": "added", "email": email}


@router.delete("/allowed-emails/{email}")
async def remove_allowed_email(email: str, admin: dict = Depends(require_admin)):
    """Remove um e-mail da allowlist (revoga o acesso de novas sessões)."""
    from app.models.allowed_email import AllowedEmail
    from app.services.audit import log_action

    email = email.strip().lower()
    async with get_db_ctx() as session:
        result = await session.execute(select(AllowedEmail).where(AllowedEmail.email == email))
        row = result.scalar_one_or_none()
        if not row:
            raise HTTPException(status_code=404, detail="E-mail não está na allowlist.")
        await session.execute(delete(AllowedEmail).where(AllowedEmail.email == email))
        await session.commit()

    await log_action("allowed_email_removed", user_id=admin["id"],
                     user_email=admin["email"], resource=email)
    return {"status": "removed", "email": email}
