"""
Testes do funil de conversão (app/services/funnel.py).

Garante que estágios e taxas saem de dados autoritativos (UserProfile, Video,
Subscription) e que a aritmética de conversão está correta, inclusive nos casos
de borda (base vazia, divisão por zero).
"""
from datetime import datetime

from app.models.billing import Subscription
from app.models.user_profile import UserProfile
from app.models.video import Video
from app.services.funnel import compute_funnel


async def _seed(db, n_users: int, video_user_ids: list[str], paid_user_ids: list[str]):
    for i in range(n_users):
        db.add(UserProfile(id=f"u{i}", email=f"u{i}@x.com", created_at=datetime.utcnow()))
    for j, uid in enumerate(video_user_ids):
        db.add(Video(filename=f"video_{j}.mp4", user_id=uid, created_at=datetime.utcnow()))
    for uid in paid_user_ids:
        db.add(Subscription(user_id=uid, plan_id="creator", status="active"))
    await db.commit()


async def test_empty_base_is_all_zero(db):
    f = await compute_funnel(db)
    assert f["stages"] == {"signups": 0, "activated": 0, "paid": 0}
    assert f["rates"] == {"activation": 0.0, "paid_conversion": 0.0, "activated_to_paid": 0.0}


async def test_funnel_counts_and_rates(db):
    # 10 cadastros; 4 usuários distintos geraram vídeo (u0 com 2 vídeos conta 1); 1 pagante
    await _seed(
        db,
        n_users=10,
        video_user_ids=["u0", "u0", "u1", "u2", "u3"],
        paid_user_ids=["u0"],
    )
    f = await compute_funnel(db)

    assert f["stages"] == {"signups": 10, "activated": 4, "paid": 1}
    assert f["rates"]["activation"] == 40.0          # 4/10
    assert f["rates"]["paid_conversion"] == 10.0      # 1/10
    assert f["rates"]["activated_to_paid"] == 25.0    # 1/4


async def test_free_subscription_not_counted_as_paid(db):
    await _seed(db, n_users=2, video_user_ids=["u0"], paid_user_ids=[])
    db.add(Subscription(user_id="u1", plan_id="free", status="active"))
    await db.commit()

    f = await compute_funnel(db)
    assert f["stages"]["paid"] == 0


async def test_canceled_subscription_not_counted_as_paid(db):
    await _seed(db, n_users=1, video_user_ids=["u0"], paid_user_ids=[])
    db.add(Subscription(user_id="u0", plan_id="creator", status="canceled"))
    await db.commit()

    f = await compute_funnel(db)
    assert f["stages"]["paid"] == 0
