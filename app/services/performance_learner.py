"""
Fase 7 — Aprendizado por Desempenho

Conecta métricas do YouTube (CTR, retenção, likes) às escolhas visuais de cada vídeo.
Uso:
  1. record_generation()  — salvo logo após gerar o vídeo
  2. update_metrics()     — chamado pelo analytics scheduler após dados chegarem do YouTube
  3. boost_scene()        — aplica pesos aprendidos ao selecionar queries no próximo vídeo
  4. get_query_weights()  — retorna dict query→score para a VisualContextEngine usar

Persiste em JSON simples. Thread-safe.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from threading import Lock

logger = logging.getLogger(__name__)

_DATA_FILE = Path(__file__).parent.parent / "static" / "outputs" / "performance_data.json"
_DECAY = 0.85       # Fator de decay por vídeo mais antigo (aprendizado recente pesa mais)
_MIN_VIDS = 3       # Número mínimo de vídeos antes de começar a ajustar


class PerformanceLearner:
    """
    Fase 7: aprende quais pexels_queries produzem vídeos com melhor desempenho.
    """

    def __init__(self, data_file: Path | None = None):
        self._file = data_file or _DATA_FILE
        self._lock = Lock()
        self._data: dict = self._load()

    # ── Persistência ──────────────────────────────────────────────────────────

    def _load(self) -> dict:
        if self._file.exists():
            try:
                return json.loads(self._file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"videos": {}, "query_scores": {}, "scene_type_scores": {}}

    def _save(self) -> None:
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.warning(f"[PerfLearner] Falha ao salvar: {exc}")

    # ── API pública ───────────────────────────────────────────────────────────

    def record_generation(
        self,
        video_id: str,
        scenes: list,
        topic: str,
        user_id: str = "",
    ) -> None:
        """
        Salva as queries e tipos de cenas usados na geração.
        Chamado logo após gerar o vídeo.
        """
        scene_data = [
            {
                "query": getattr(s, "pexels_query", ""),
                "scene_type": getattr(s, "scene_type", ""),
                "mood": getattr(s, "mood", ""),
                "camera_motion": getattr(s, "camera_motion", ""),
                "emphasis": getattr(s, "emphasis", False),
            }
            for s in scenes
        ]
        with self._lock:
            self._data.setdefault("videos", {})[video_id] = {
                "topic": topic,
                "user_id": user_id,
                "generated_at": time.time(),
                "scenes": scene_data,
                "metrics": {},          # preenchido por update_metrics()
            }
            self._save()
        logger.debug(f"[PerfLearner] Geração registrada: {video_id}")

    def update_metrics(
        self,
        video_id: str,
        ctr: float = 0.0,
        retention_avg: float = 0.0,
        likes: int = 0,
        views: int = 0,
    ) -> None:
        """
        Atualiza métricas do YouTube e recalcula scores de queries/tipos.
        ctr: 0-1 (click-through rate)
        retention_avg: 0-1 (média de retenção)
        """
        with self._lock:
            video = self._data.get("videos", {}).get(video_id)
            if not video:
                logger.warning(f"[PerfLearner] Vídeo {video_id} não encontrado")
                return

            video["metrics"] = {
                "ctr": ctr,
                "retention_avg": retention_avg,
                "likes": likes,
                "views": views,
                "updated_at": time.time(),
            }

            # Score combinado: CTR tem peso 50%, retenção 40%, likes/views 10%
            likes_rate = min(likes / max(views, 1), 0.1) * 10  # normaliza 0-1
            combined_score = ctr * 0.5 + retention_avg * 0.4 + likes_rate * 0.1

            # Propaga score para queries e tipos de cenas usados
            for scene in video.get("scenes", []):
                query = scene.get("query", "")
                if query:
                    self._update_query_score(query, combined_score)
                stype = scene.get("scene_type", "")
                if stype:
                    self._update_scene_type_score(stype, combined_score)

            self._save()
        logger.info(f"[PerfLearner] Métricas atualizadas: {video_id} score={combined_score:.2f}")

    def get_query_weights(self, topic: str = "") -> dict[str, float]:
        """
        Retorna dict {query: weight} onde weight > 1.0 = bom desempenho, < 1.0 = ruim.
        """
        scores = self._data.get("query_scores", {})
        if len(scores) < _MIN_VIDS:
            return {}   # Sem dados suficientes ainda

        # Normaliza: média=1.0, range ~0.5–1.5
        values = list(scores.values())
        if not values:
            return {}
        avg = sum(v["score"] for v in values) / len(values)
        if avg == 0:
            return {}

        return {
            q: round(min(v["score"] / avg, 2.0), 3)
            for q, v in scores.items()
            if v.get("count", 0) >= 2   # precisa de pelo menos 2 amostras
        }

    def get_best_scene_types(self) -> dict[str, float]:
        """Retorna {scene_type: performance_multiplier}."""
        scores = self._data.get("scene_type_scores", {})
        values = [v["score"] for v in scores.values() if v.get("count", 0) >= 2]
        if not values:
            return {}
        avg = sum(values) / len(values)
        if avg == 0:
            return {}
        return {k: round(v["score"] / avg, 2) for k, v in scores.items()}

    def boost_scene(self, scene, topic: str = "") -> None:
        """
        Ajusta a pexels_query da cena baseado no histórico de desempenho.
        Modifica scene in-place.
        """
        weights = self.get_query_weights(topic)
        if not weights:
            return

        current_query = getattr(scene, "pexels_query", "")
        current_weight = weights.get(current_query, 1.0)

        # Se a query atual tem desempenho ruim (<0.7), tenta substituir por melhor
        if current_weight < 0.7 and scene.visual_keywords:
            # Procura query com melhor score que contenha keywords similares
            kw_set = set(scene.visual_keywords)
            best_query, best_weight = current_query, current_weight
            for q, w in weights.items():
                if w > best_weight:
                    q_words = set(q.lower().split())
                    if kw_set & q_words:   # tem palavras em comum
                        best_query, best_weight = q, w

            if best_query != current_query:
                logger.debug(
                    f"[PerfLearner] Query melhorada: '{current_query}' ({current_weight:.2f}) "
                    f"→ '{best_query}' ({best_weight:.2f})"
                )
                scene.pexels_query = best_query

    def stats(self) -> dict:
        with self._lock:
            return {
                "videos_tracked": len(self._data.get("videos", {})),
                "queries_scored": len(self._data.get("query_scores", {})),
                "scene_types_scored": len(self._data.get("scene_type_scores", {})),
            }

    # ── Internos ─────────────────────────────────────────────────────────────

    def _update_query_score(self, query: str, score: float) -> None:
        q = " ".join(query.lower().split())
        entry = self._data.setdefault("query_scores", {}).setdefault(q, {"score": 0.5, "count": 0})
        # EMA com decay
        n = entry["count"]
        entry["score"] = round(entry["score"] * _DECAY + score * (1 - _DECAY), 4)
        entry["count"] = n + 1

    def _update_scene_type_score(self, scene_type: str, score: float) -> None:
        entry = self._data.setdefault("scene_type_scores", {}).setdefault(
            scene_type, {"score": 0.5, "count": 0}
        )
        entry["score"] = round(entry["score"] * _DECAY + score * (1 - _DECAY), 4)
        entry["count"] += 1


# Singleton
_default_learner: PerformanceLearner | None = None


def get_performance_learner() -> PerformanceLearner:
    global _default_learner
    if _default_learner is None:
        _default_learner = PerformanceLearner()
    return _default_learner
